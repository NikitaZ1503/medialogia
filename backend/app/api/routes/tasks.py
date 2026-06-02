from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.db.models import AnalysisResult, ExtractedText, SourceItem, Task, TaskStatus
from app.db.session import get_db
from app.schemas.tasks import (
    CreateTaskRequest,
    CreateTaskResponse,
    FileInfo,
    RegisterFileRequest,
    TaskFilesResponse,
    TaskReport,
    TaskStatusResponse,
    TranscribeResponse,
)
from app.services.task_service import create_task, find_completed_task_by_url, register_media
from app.worker.tasks import download_task, transcribe_task

router = APIRouter()


@router.post("/tasks", response_model=CreateTaskResponse)
def post_task(body: CreateTaskRequest, db: Session = Depends(get_db)):
    """Вариант A: загрузка по URL (парсер) → SourceItem в БД → транскрибация."""
    url = str(body.url)
    existing = find_completed_task_by_url(db, url)
    if existing:
        return CreateTaskResponse(task_id=existing.id, status=existing.status)

    task = create_task(db, url)
    download_task.delay(str(task.id))
    return CreateTaskResponse(task_id=task.id, status=task.status)


@router.post("/tasks/from-file", response_model=TranscribeResponse)
def post_task_from_file(body: RegisterFileRequest, db: Session = Depends(get_db)):
    """Вариант B: видео уже добавлено в БД вручную → сразу транскрибация без парсера."""
    task, source_item = register_media(
        db,
        file_path=body.file_path,
        title=body.title,
        platform=body.platform,
        content_type=body.content_type,
        author=body.author,
        original_url=body.original_url,
    )
    transcribe_task.delay(str(source_item.id))
    return TranscribeResponse(task_id=task.id, source_item_id=source_item.id, status=task.status)


@router.post("/source-items/{source_item_id}/transcribe", response_model=TranscribeResponse)
def post_transcribe_source_item(source_item_id: UUID, db: Session = Depends(get_db)):
    """Запуск транскрибации для записи, которую парсер уже положил в БД."""
    source_item = db.get(SourceItem, source_item_id)
    if not source_item:
        raise HTTPException(status_code=404, detail="SourceItem not found")
    transcribe_task.delay(str(source_item.id))
    task = db.get(Task, source_item.task_id)
    return TranscribeResponse(
        task_id=source_item.task_id,
        source_item_id=source_item.id,
        status=task.status if task else "queued",
    )


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: UUID, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskStatusResponse(
        task_id=task.id,
        url=task.url,
        status=task.status,
        error_message=task.error_message,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("/tasks/{task_id}/result", response_model=TaskReport)
def get_task_result(task_id: UUID, db: Session = Depends(get_db)):
    task = (
        db.query(Task)
        .options(
            joinedload(Task.source_items)
            .joinedload(SourceItem.extracted_texts),
            joinedload(Task.source_items).joinedload(SourceItem.analysis_results),
        )
        .filter(Task.id == task_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != TaskStatus.COMPLETED.value:
        raise HTTPException(status_code=409, detail=f"Task not ready, status: {task.status}")

    return _build_report(task)


@router.get("/tasks/{task_id}/files", response_model=TaskFilesResponse)
def get_task_files(task_id: UUID, db: Session = Depends(get_db)):
    task = (
        db.query(Task)
        .options(joinedload(Task.source_items).joinedload(SourceItem.media_files))
        .filter(Task.id == task_id)
        .first()
    )
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    files: list[FileInfo] = []
    for item in task.source_items:
        for mf in item.media_files:
            files.append(
                FileInfo(
                    file_type=mf.file_type,
                    file_path=mf.file_path,
                    mime_type=mf.mime_type,
                    size_bytes=mf.size_bytes,
                )
            )
    return TaskFilesResponse(task_id=task.id, files=files)


def _build_report(task: Task) -> TaskReport:
    from app.schemas.tasks import AnalysisBlock, EntitiesBlock, SentimentBlock, SourceBlock, TranscriptBlock

    source_item = task.source_items[0] if task.source_items else None
    source = SourceBlock(url=task.url)
    transcript = None
    analysis = None

    if source_item:
        source = SourceBlock(
            url=source_item.original_url or task.url,
            platform=source_item.platform,
            content_type=source_item.content_type,
            title=source_item.title,
            author=source_item.author,
            published_at=source_item.published_at.isoformat() if source_item.published_at else None,
        )
        transcript_row = next(
            (t for t in source_item.extracted_texts if t.text_type == "transcript"),
            None,
        )
        if transcript_row and transcript_row.content:
            raw = transcript_row.content
            transcript = TranscriptBlock(language=transcript_row.language, text=raw)

        result: AnalysisResult | None = (
            source_item.analysis_results[0] if source_item.analysis_results else None
        )
        if result:
            sentiment = None
            if result.sentiment:
                sentiment = SentimentBlock(**result.sentiment)
            entities = EntitiesBlock(**(result.entities or {}))
            analysis = AnalysisBlock(
                summary=result.summary,
                topics=result.topics or [],
                sentiment=sentiment,
                entities=entities,
                key_points=result.key_points or [],
                risks=result.risks or [],
            )

    return TaskReport(task_id=task.id, source=source, transcript=transcript, analysis=analysis)
