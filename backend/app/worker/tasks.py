from uuid import UUID

from app.db.session import get_session_factory
from app.services.pipeline import IngestPipeline, TranscriptionPipeline
from app.worker.celery_app import celery_app


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30)
def download_task(self, task_id: str) -> None:
    """Стадия 1: скачать материал по URL и сохранить в БД, затем — транскрибация."""
    db = get_session_factory()()
    try:
        source_item_id = IngestPipeline().run(db, UUID(task_id))
        transcribe_task.delay(str(source_item_id))
    except Exception as exc:
        db.close()
        raise self.retry(exc=exc)
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30)
def transcribe_task(self, source_item_id: str) -> None:
    """Стадия 2: взять запись из БД и прогнать транскрибацию + анализ.

    Источник записи неважен: парсер по ссылке или ручное добавление в БД.
    """
    db = get_session_factory()()
    try:
        TranscriptionPipeline().run(db, UUID(source_item_id))
    except Exception as exc:
        db.close()
        raise self.retry(exc=exc)
    finally:
        db.close()
