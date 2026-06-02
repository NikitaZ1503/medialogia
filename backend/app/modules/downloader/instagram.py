"""Instagram: скачивание через yt-dlp.

Многие посты/reels Instagram недоступны анонимно — нужен файл cookies авторизованного
аккаунта (Netscape format). Путь задаётся через INSTAGRAM_COOKIES_FILE в .env.
"""

from pathlib import Path

from app.config import get_settings
from app.modules.downloader.ytdlp_base import YtDlpDownloader


class InstagramDownloader(YtDlpDownloader):
    platform = "instagram"

    def ydl_opts(self, output_dir: Path) -> dict:
        opts = super().ydl_opts(output_dir)
        cookies = get_settings().instagram_cookies_file
        if cookies and Path(cookies).exists():
            opts["cookiefile"] = cookies
        return opts
