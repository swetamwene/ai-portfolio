from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app import limits


class Health(BaseModel):
    status: str


class SessionOut(BaseModel):
    token: str
    expires_at: datetime


class UploadIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    size: int = Field(gt=0)


class UploadOut(BaseModel):
    document_id: UUID
    upload_url: str
    content_type: str  # the browser must send this header with the PUT


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    status: str
    pages: int | None
    chunks_done: int
    chunks_total: int | None
    error: str | None
    is_demo: bool


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=limits.MAX_QUESTION_CHARS, pattern=r"\S")
    demo: bool = False  # search the shared demo corpus instead of your own documents


class CleanupOut(BaseModel):
    deleted_sessions: int
    deleted_files: int
