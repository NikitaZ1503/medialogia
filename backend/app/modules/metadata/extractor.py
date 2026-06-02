from dataclasses import dataclass
from datetime import datetime

from app.modules.downloader.base import DownloadResult


@dataclass
class SourceMetadata:
    platform: str
    content_type: str
    title: str | None
    description: str | None
    author: str | None
    published_at: datetime | None
    duration_sec: int | None
    original_url: str


class MetadataExtractor:
    def from_download(self, download: DownloadResult) -> SourceMetadata:
        return SourceMetadata(
            platform=download.platform,
            content_type=download.content_type,
            title=download.title,
            description=download.description,
            author=download.author,
            published_at=download.published_at,
            duration_sec=download.duration_sec,
            original_url=download.original_url,
        )
