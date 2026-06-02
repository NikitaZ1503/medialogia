"""Опциональное обогащение метаданных через YouTube Data API v3 (не скачивание)."""

from datetime import datetime

import httpx

from app.config import get_settings
from app.modules.downloader.base import DownloadResult


def enrich_metadata_from_api(download: DownloadResult) -> DownloadResult:
    settings = get_settings()
    if not settings.youtube_api_key:
        return download

    video_id = download.raw_info.get("id")
    if not video_id:
        return download

    url = "https://www.googleapis.com/youtube/v3/videos"
    params = {"part": "snippet,contentDetails", "id": video_id, "key": settings.youtube_api_key}

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            items = resp.json().get("items", [])
    except httpx.HTTPError:
        return download

    if not items:
        return download

    snippet = items[0].get("snippet", {})
    download.title = download.title or snippet.get("title")
    download.description = download.description or snippet.get("description")
    download.author = download.author or snippet.get("channelTitle")
    published = snippet.get("publishedAt")
    if published and not download.published_at:
        download.published_at = datetime.fromisoformat(published.replace("Z", "+00:00"))
    return download
