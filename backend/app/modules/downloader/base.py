from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class DownloadResult:
    original_url: str
    platform: str
    title: str | None = None
    description: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    duration_sec: int | None = None
    content_type: str = "video"
    media_path: Path | None = None
    thumbnails: list[str] = field(default_factory=list)
    raw_info: dict = field(default_factory=dict)
