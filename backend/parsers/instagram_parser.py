"""Парсер Instagram.

Скачивает ролик (reels/post) по ссылке, кладёт в БД и отправляет на транскрибацию.
Меняй только VIDEO_URL ниже и запускай:

    docker compose exec backend python parsers/instagram_parser.py

Если Instagram отдаёт ошибку доступа/логина — нужен файл cookies авторизованного
аккаунта. Положи cookies.txt (Netscape format) в storage/cookies/instagram.txt
и пропиши путь в .env: INSTAGRAM_COOKIES_FILE=/storage/cookies/instagram.txt
"""

from pathlib import Path

from app.config import get_settings
from app.db.session import get_session_factory
from app.modules.downloader.instagram import InstagramDownloader
from app.services.task_service import register_download
from app.worker.tasks import transcribe_task

# === Меняй только эту строку ===
VIDEO_URL = "https://www.instagram.com/reel/DWypM-siGYS/"
# ===============================


def main() -> None:
    download_dir = Path(get_settings().storage_path) / "downloads" / "instagram"
    print(f"Скачиваю: {VIDEO_URL}")
    download = InstagramDownloader().download(VIDEO_URL, download_dir)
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
