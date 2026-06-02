from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class CreateTaskRequest(BaseModel):
    url: HttpUrl


class RegisterFileRequest(BaseModel):
    file_path: str
    title: str | None = None
    platform: str = "manual"
    content_type: str = "video"
    author: str | None = None
    original_url: str | None = None


class CreateTaskResponse(BaseModel):
    task_id: UUID
    status: str


class TranscribeResponse(BaseModel):
    task_id: UUID
    source_item_id: UUID
    status: str


class TaskStatusResponse(BaseModel):
    task_id: UUID
    url: str
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class TranscriptSegment(BaseModel):
    start: float
    end: float
    text: str


class TranscriptBlock(BaseModel):
    language: str | None = None
    text: str | None = None
    segments: list[TranscriptSegment] = Field(default_factory=list)


class SentimentBlock(BaseModel):
    label: str
    confidence: float


class EntitiesBlock(BaseModel):
    persons: list[str] = Field(default_factory=list)
    organizations: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)


class AnalysisBlock(BaseModel):
    summary: str | None = None
    topics: list[str] = Field(default_factory=list)
    sentiment: SentimentBlock | None = None
    entities: EntitiesBlock = Field(default_factory=EntitiesBlock)
    key_points: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


class SourceBlock(BaseModel):
    url: str
    platform: str | None = None
    content_type: str | None = None
    title: str | None = None
    author: str | None = None
    published_at: str | None = None


class TaskReport(BaseModel):
    task_id: UUID
    source: SourceBlock
    transcript: TranscriptBlock | None = None
    analysis: AnalysisBlock | None = None


class FileInfo(BaseModel):
    file_type: str | None
    file_path: str | None
    mime_type: str | None
    size_bytes: int | None


class TaskFilesResponse(BaseModel):
    task_id: UUID
    files: list[FileInfo]
