"""TikTok: скачивание через yt-dlp (публичные ролики не требуют авторизации)."""

from app.modules.downloader.ytdlp_base import YtDlpDownloader


class TikTokDownloader(YtDlpDownloader):
    platform = "tiktok"
