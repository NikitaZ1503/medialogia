"""Общая логика скачивания через yt-dlp. Конкретные платформы наследуются от базы."""

from datetime import datetime
from pathlib import Path

import yt_dlp

from app.config import get_settings
from app.modules.downloader.base import DownloadResult


class YtDlpDownloader:
    """Базовый загрузчик. Подклассы задают `platform` и при желании переопределяют опции."""

    platform: str = "generic"

    def ydl_opts(self, output_dir: Path) -> dict:
        # Качаем полноценное видео (видео+аудио), а не только звук — аудио для
        # транскрибации извлекается уже на стадии обработки через ffmpeg.
        return {
            "outtmpl": str(output_dir / "%(extractor)s_%(id)s.%(ext)s"),
            "format": "bestvideo*+bestaudio/best",
            "merge_output_format": "mp4",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }

    def download(self, url: str, output_dir: Path) -> DownloadResult:
        settings = get_settings()
        output_dir.mkdir(parents=True, exist_ok=True)

        with yt_dlp.YoutubeDL(self.ydl_opts(output_dir)) as ydl:
            info = ydl.extract_info(url, download=True)
            media_path = Path(ydl.prepare_filename(info))
            if not media_path.exists():
                # после merge расширение могло смениться (например на .mp4) —
                # берём самый крупный файл с этим id (это итоговое видео).
                candidates = sorted(
                    output_dir.glob(f"*{info.get('id')}*"),
                    key=lambda p: p.stat().st_size,
                    reverse=True,
                )
                media_path = candidates[0] if candidates else media_path

        duration = info.get("duration")
        if duration and duration > settings.max_video_duration_sec:
            raise ValueError(f"Видео длиннее лимита ({settings.max_video_duration_sec} c)")
        if media_path.exists() and media_path.stat().st_size > settings.max_file_size_bytes:
            raise ValueError("Файл превышает лимит размера")

        return DownloadResult(
            original_url=url,
            platform=self.platform,
            title=info.get("title") or info.get("description"),
            description=info.get("description"),
            author=info.get("uploader") or info.get("channel") or info.get("creator"),
            published_at=self._parse_upload_date(info.get("upload_date")),
            duration_sec=int(duration) if duration else None,
            content_type="video",
            media_path=media_path,
            thumbnails=[info["thumbnail"]] if info.get("thumbnail") else [],
            raw_info=info,
        )

    @staticmethod
    def _parse_upload_date(value: str | None) -> datetime | None:
        if not value:
            return None
        try:
            return datetime.strptime(value, "%Y%m%d")
        except ValueError:
            return None
