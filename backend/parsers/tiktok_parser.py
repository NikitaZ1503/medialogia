from pathlib import Path

from app.config import get_settings
from app.db.session import get_session_factory
from app.modules.downloader.tiktok import TikTokDownloader
from app.services.task_service import register_download
from app.worker.tasks import transcribe_task

# === Меняем эту ссылку ===
VIDEO_URL = "https://www.tiktok.com/@art_concept_design_/video/7057290833443163393"
# ===============================


def main() -> None:
    download_dir = Path(get_settings().storage_path) / "downloads" / "tiktok"
    print(f"Скачиваю: {VIDEO_URL}")
    download = TikTokDownloader().download(VIDEO_URL, download_dir)
    print(f"Скачано: {download.title!r} -> {download.media_path}")

    db = get_session_factory()()
    try:
        task, source_item = register_download(db, download)
    finally:
        db.close()

    transcribe_task.delay(str(source_item.id))
    print(f"В очереди на транскрибацию. task_id={task.id} source_item_id={source_item.id}")


if __name__ == "__main__":
    main()
