from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.db.models import MediaFile, ProcessingLog, SourceItem, Task, TaskStatus

if TYPE_CHECKING:
    from app.modules.downloader.base import DownloadResult


def create_task(db: Session, url: str) -> Task:
    task = Task(url=url, status=TaskStatus.QUEUED.value)
    db.add(task)
    db.flush()
    db.add(ProcessingLog(task_id=task.id, stage="task_created", message=url))
    db.commit()
    db.refresh(task)
    return task


def register_media(
    db: Session,
    *,
    file_path: str,
    title: str | None = None,
    platform: str = "manual",
    content_type: str = "video",
    author: str | None = None,
    original_url: str | None = None,
) -> tuple[Task, SourceItem]:
    """Ручное добавление видео в БД без парсера: создаёт Task + SourceItem + MediaFile.

    Файл должен уже лежать на диске (например, в /storage). Транскрибация
    запускается отдельным таском по возвращённому source_item.id.
    """
    path = Path(file_path)
    size = path.stat().st_size if path.exists() else None

    task = Task(url=original_url or file_path, status=TaskStatus.DOWNLOADED.value)
    db.add(task)
    db.flush()
    db.add(ProcessingLog(task_id=task.id, stage="task_created", message=file_path))

    source_item = SourceItem(
        task_id=task.id,
        platform=platform,
        content_type=content_type,
        title=title,
        author=author,
        original_url=original_url,
    )
    db.add(source_item)
    db.flush()

    db.add(
        MediaFile(
            source_item_id=source_item.id,
            file_type="source",
            file_path=file_path,
            mime_type=None,
            size_bytes=size,
        )
    )
    db.add(ProcessingLog(task_id=task.id, stage="media_registered", message=file_path))
    db.commit()
    db.refresh(task)
    db.refresh(source_item)
    return task, source_item


def register_download(db: Session, download: "DownloadResult") -> tuple[Task, SourceItem]:
    """Регистрирует уже скачанный парсером ролик в БД: Task + SourceItem + MediaFile.

    Метаданные берутся из результата скачивания (yt-dlp). Транскрибация запускается
    отдельно по возвращённому source_item.id.
    """
    media_path = download.media_path
    size = media_path.stat().st_size if media_path and media_path.exists() else None

    task = Task(url=download.original_url, status=TaskStatus.DOWNLOADED.value)
    db.add(task)
    db.flush()
    db.add(ProcessingLog(task_id=task.id, stage="task_created", message=download.original_url))
    db.add(ProcessingLog(task_id=task.id, stage="download_completed", message=download.platform))

    source_item = SourceItem(
        task_id=task.id,
        platform=download.platform,
        content_type=download.content_type,
        title=download.title,
        description=download.description,
        author=download.author,
        published_at=download.published_at,
        duration_sec=download.duration_sec,
        original_url=download.original_url,
    )
    db.add(source_item)
    db.flush()

    if media_path:
        db.add(
            MediaFile(
                source_item_id=source_item.id,
                file_type="source",
                file_path=str(media_path),
                mime_type=None,
                size_bytes=size,
            )
        )
    db.commit()
    db.refresh(task)
    db.refresh(source_item)
    return task, source_item


def find_completed_task_by_url(db: Session, url: str) -> Task | None:
    return (
        db.query(Task)
        .filter(Task.url == url, Task.status == TaskStatus.COMPLETED.value)
        .order_by(Task.created_at.desc())
        .first()
    )


def update_task_status(
    db: Session,
    task: Task,
    status: TaskStatus,
    *,
    error_message: str | None = None,
    log_stage: str | None = None,
    log_message: str | None = None,
) -> None:
    task.status = status.value
    if error_message is not None:
        task.error_message = error_message
    if log_stage:
        db.add(ProcessingLog(task_id=task.id, stage=log_stage, message=log_message))
    db.commit()
