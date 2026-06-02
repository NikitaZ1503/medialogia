"""Конвейер разбит на две независимые стадии:

1. IngestPipeline      — скачивание по URL (парсер) → SourceItem + MediaFile в БД.
2. TranscriptionPipeline — берёт SourceItem из БД → аудио → транскрибация → анализ.

Стадия транскрибации не знает, кто создал запись: парсер по ссылке
или пользователь вручную добавил видео в БД.
"""

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import (
    AnalysisResult,
    ExtractedText,
    MediaFile,
    SourceItem,
    Task,
    TaskStatus,
)
from app.modules.downloader.youtube import YouTubeDownloader
from app.modules.metadata.extractor import MetadataExtractor
from app.modules.nlp.analyzer import NLPAnalyzer
from app.modules.transcription.whisper import WhisperTranscriber
from app.modules.video.processor import VideoProcessor
from app.services.task_service import update_task_status


def select_media_for_transcription(source_item: SourceItem) -> MediaFile | None:
    """Аудио предпочтительнее (готово к Whisper), иначе исходный медиафайл."""
    if not source_item.media_files:
        return None
    audio = next((m for m in source_item.media_files if m.file_type == "audio"), None)
    return audio or source_item.media_files[0]


class IngestPipeline:
    """Стадия загрузки: URL → файл → запись в БД. Используется парсерами."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.downloader = YouTubeDownloader()
        self.metadata = MetadataExtractor()

    def run(self, db: Session, task_id: UUID) -> UUID:
        task = db.get(Task, task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found")

        work_dir = Path(self.settings.storage_path) / str(task_id)
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            update_task_status(db, task, TaskStatus.PROCESSING, log_stage="download_started")

            download = self.downloader.download(task.url, work_dir)
            meta = self.metadata.from_download(download)
            source_item = SourceItem(
                task_id=task.id,
                platform=meta.platform,
                content_type=meta.content_type,
                title=meta.title,
                description=meta.description,
                author=meta.author,
                published_at=meta.published_at,
                duration_sec=meta.duration_sec,
                original_url=meta.original_url,
            )
            db.add(source_item)
            db.flush()

            if download.media_path:
                db.add(
                    MediaFile(
                        source_item_id=source_item.id,
                        file_type="source",
                        file_path=str(download.media_path),
                        mime_type=None,
                        size_bytes=download.media_path.stat().st_size,
                    )
                )

            update_task_status(
                db, task, TaskStatus.DOWNLOADED, log_stage="download_completed"
            )
            return source_item.id
        except Exception as exc:
            _mark_failed(db, task_id, exc)
            raise


class TranscriptionPipeline:
    """Стадия обработки: SourceItem из БД → аудио → транскрибация → анализ."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.video = VideoProcessor()
        self.transcriber = WhisperTranscriber()
        self.nlp = NLPAnalyzer()

    def run(self, db: Session, source_item_id: UUID) -> None:
        source_item = db.get(SourceItem, source_item_id)
        if not source_item:
            raise ValueError(f"SourceItem {source_item_id} not found")
        task = db.get(Task, source_item.task_id)
        if not task:
            raise ValueError(f"Task for source_item {source_item_id} not found")

        report_dir = self._build_report_dir(source_item)
        self._write_metadata_file(report_dir, source_item)

        try:
            media = select_media_for_transcription(source_item)
            media_path = Path(media.file_path) if media and media.file_path else None
            if not media_path or not media_path.exists():
                raise FileNotFoundError(
                    f"Media file for source_item {source_item_id} not found on disk"
                )

            update_task_status(
                db,
                task,
                TaskStatus.TRANSCRIBING,
                log_stage="audio_extraction",
                log_message=str(report_dir),
            )
            self._store_source_video(db, source_item, report_dir, media_path)

            audio_path = self.video.extract_audio(media_path, report_dir)
            if audio_path and audio_path != media_path:
                db.add(
                    MediaFile(
                        source_item_id=source_item.id,
                        file_type="audio",
                        file_path=str(audio_path),
                        mime_type="audio/wav",
                        size_bytes=audio_path.stat().st_size,
                    )
                )
                update_task_status(db, task, TaskStatus.TRANSCRIBING, log_stage="audio_extracted")

            update_task_status(
                db, task, TaskStatus.TRANSCRIBING, log_stage="transcription_started"
            )
            transcript = self.transcriber.transcribe(audio_path or media_path)
            db.add(
                ExtractedText(
                    source_item_id=source_item.id,
                    text_type="transcript",
                    language=transcript.language,
                    content=transcript.text,
                )
            )
            self._write_transcript_file(report_dir, transcript)
            update_task_status(
                db, task, TaskStatus.TRANSCRIBING, log_stage="transcription_completed"
            )

            update_task_status(db, task, TaskStatus.ANALYZING, log_stage="analysis_started")
            analysis = self.nlp.analyze(transcript.text)
            db.add(
                AnalysisResult(
                    source_item_id=source_item.id,
                    summary=analysis.summary,
                    topics=analysis.topics,
                    sentiment=analysis.sentiment,
                    entities=analysis.entities,
                    key_points=analysis.key_points,
                    risks=analysis.risks,
                    raw_result=analysis.raw,
                )
            )
            self._write_analysis_file(report_dir, analysis)
            update_task_status(db, task, TaskStatus.ANALYZING, log_stage="analysis_completed")

            update_task_status(db, task, TaskStatus.COMPLETED, log_stage="task_completed")
        except Exception as exc:
            _mark_failed(db, task.id, exc)
            raise

    def _build_report_dir(self, source_item: SourceItem) -> Path:
        title = (source_item.title or "").strip() or "untitled"
        safe_title = re.sub(r'[\\/:*?"<>|]+', "_", title)
        safe_title = re.sub(r"\s+", " ", safe_title).strip()[:80]
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        report_dir = Path(self.settings.storage_path) / "reports" / f"{safe_title}_{stamp}"
        report_dir.mkdir(parents=True, exist_ok=True)
        return report_dir

    _AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".opus", ".ogg", ".aac", ".flac"}

    def _store_source_video(
        self, db: Session, source_item: SourceItem, report_dir: Path, media_path: Path
    ) -> None:
        """Копирует исходное видео в папку отчёта и регистрирует его в БД.

        Если источник — аудиофайл (например, ручная загрузка только звука),
        копировать нечего.
        """
        suffix = media_path.suffix.lower()
        if suffix in self._AUDIO_EXTS:
            return

        target = report_dir / f"video{suffix or '.mp4'}"
        if media_path.resolve() == target.resolve():
            return
        shutil.copy2(media_path, target)

        already = any(m.file_type == "video" for m in source_item.media_files)
        if not already:
            db.add(
                MediaFile(
                    source_item_id=source_item.id,
                    file_type="video",
                    file_path=str(target),
                    mime_type="video/mp4",
                    size_bytes=target.stat().st_size,
                )
            )

    @staticmethod
    def _write_metadata_file(report_dir: Path, source_item: SourceItem) -> None:
        path = report_dir / "metadata.json"
        data = {
            "platform": source_item.platform,
            "title": source_item.title,
            "author": source_item.author,
            "original_url": source_item.original_url,
            "published_at": source_item.published_at.isoformat()
            if source_item.published_at
            else None,
            "duration_sec": source_item.duration_sec,
            "description": source_item.description,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    @staticmethod
    def _write_transcript_file(report_dir: Path, transcript) -> None:
        path = report_dir / "transcript.txt"
        lines = [f"Язык: {transcript.language or 'не определён'}", "", transcript.text or ""]
        if transcript.segments:
            lines += ["", "--- Сегменты (тайм-коды) ---"]
            for seg in transcript.segments:
                lines.append(f"[{seg['start']:.1f}-{seg['end']:.1f}] {seg['text']}")
        path.write_text("\n".join(lines), encoding="utf-8")

    @staticmethod
    def _write_analysis_file(report_dir: Path, analysis) -> None:
        path = report_dir / "analysis.json"
        data = {
            "summary": analysis.summary,
            "topics": analysis.topics,
            "sentiment": analysis.sentiment,
            "entities": analysis.entities,
            "key_points": analysis.key_points,
            "risks": analysis.risks,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _mark_failed(db: Session, task_id: UUID, exc: Exception) -> None:
    db.rollback()
    task = db.get(Task, task_id)
    if task:
        update_task_status(
            db,
            task,
            TaskStatus.FAILED,
            error_message=str(exc),
            log_stage="task_failed",
            log_message=str(exc),
        )
