"""YouTube: скачивание через yt-dlp + опциональное обогащение метаданных YouTube Data API."""

from pathlib import Path

from app.modules.downloader.base import DownloadResult
from app.modules.downloader.youtube_api import enrich_metadata_from_api
from app.modules.downloader.ytdlp_base import YtDlpDownloader


class YouTubeDownloader(YtDlpDownloader):
    platform = "youtube"

    def ydl_opts(self, output_dir: Path) -> dict:
        opts = super().ydl_opts(output_dir)
        opts["outtmpl"] = str(output_dir / "%(id)s.%(ext)s")
        return opts

    def download(self, url: str, output_dir: Path) -> DownloadResult:
        result = super().download(url, output_dir)
        return enrich_metadata_from_api(result)
