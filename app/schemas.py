from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_no: int
    file_path: str
    sha256: str
    created_by: str
    reason: str
    created_at: datetime


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    title: str
    format: str
    current_version_id: str | None
    created_at: datetime
    versions: list[DocumentVersionOut] = []


class FromTemplateRequest(BaseModel):
    template_name: str = Field(min_length=1, max_length=120)
    title: str | None = Field(default=None, max_length=255)


class AISuggestRequest(BaseModel):
    paragraph_index: int = Field(ge=0)
    instruction: str = Field(min_length=1, max_length=1000)


class AISuggestionPayload(BaseModel):
    suggested_text: str
    rationale: str


class AISuggestResponse(BaseModel):
    edit_request_id: str
    suggestion_id: str
    paragraph_index: int
    original_text: str
    suggested_text: str
    rationale: str
    status: str
    model: str


class ProofreadRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    language: str = Field(default="en-US", max_length=16)


class ProofreadMatch(BaseModel):
    offset: int
    length: int
    message: str
    replacements: list[str]


class ProofreadResponse(BaseModel):
    available: bool
    matches: list[ProofreadMatch]


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str = Field(default="", max_length=1000)


class ReviewResponse(BaseModel):
    suggestion_id: str
    status: str
    decision: str
    comment: str


class ApplyResponse(BaseModel):
    document_id: str
    suggestion_id: str
    new_version_id: str
    version_no: int
    sha256: str
    status: str


class ExportResponse(BaseModel):
    document_id: str
    pdf_path: str
    version_no: int


class RestoreResponse(BaseModel):
    document_id: str
    restored_from_version_id: str
    new_version_id: str
    version_no: int
    sha256: str


class ParagraphOut(BaseModel):
    index: int
    text: str


class ParagraphsResponse(BaseModel):
    document_id: str
    version_no: int
    paragraphs: list[ParagraphOut]
    extra: dict[str, Any] | None = None
