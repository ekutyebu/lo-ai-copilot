from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str
    plan_tier: str = "free"
    monthly_quota: int = 50
    requests_used: int = 0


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


class DocumentBlock(BaseModel):
    type: Literal["heading_1", "heading_2", "paragraph", "bullet_list", "table"]
    text: str = ""
    items: list[str] = []
    rows: list[list[str]] = []


class DocumentPlan(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    theme_name: str = "Modern Slate"
    add_page_numbers: bool = True
    blocks: list[DocumentBlock] = Field(min_length=1)


class ThemeSpec(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    bg_primary: str = "#0B0C0E"
    bg_surface: str = "#18191D"
    border_color: str = "#27282E"
    text_primary: str = "#ECEEF2"
    text_muted: str = "#8B8F99"
    primary_color: str = "#3B82F6"
    accent_color: str = "#22C55E"
    symbol_style: str = "colibre_dark"
    color_scheme: str = "LibreOffice Dark"
    ui_mode: str = "standard"
    heading_font: str = "Liberation Sans"
    body_font: str = "Liberation Serif"
    heading_size_pt: int = Field(default=16, ge=10, le=36)
    body_size_pt: int = Field(default=11, ge=8, le=20)
    line_spacing_pct: int = Field(default=115, ge=100, le=200)


class ThemePresetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    name: str
    description: str
    spec_json: dict[str, Any]
    created_at: datetime


class ChatTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    document_id: str | None = None
    persona_id: str | None = None
    workspace_id: str | None = None
    mode: Literal["auto", "edit_doc", "generate_doc", "create_theme", "chat"] = "auto"
    no_server_history: bool = False
    model_override: str | None = None


class PersonaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    system_prompt: str = Field(min_length=1, max_length=2000)
    default_model: str = "llama3.2:1b"


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    instructions: str = ""
    pinned_doc_ids: list[str] = []


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    intent: str
    content: str
    payload_json: dict[str, Any]
    document_id: str | None
    version_id: str | None
    created_at: datetime


class CopilotSettingsOut(BaseModel):
    ollama_url: str
    ollama_model: str
    languagetool_url: str
    uno_host: str
    uno_port: int


class CopilotSettingsUpdate(BaseModel):
    ollama_model: str | None = Field(default=None, min_length=1, max_length=120)
    ollama_url: str | None = None
    languagetool_url: str | None = None


class EditActionPlan(BaseModel):
    summary: str = Field(min_length=1, max_length=500)
    action: Literal["replace_paragraph", "append_paragraph", "find_replace"]
    paragraph_index: int = Field(default=0, ge=0)
    expected_old: str = ""
    new_text: str = ""
    find_text: str = ""
    replace_text: str = ""
