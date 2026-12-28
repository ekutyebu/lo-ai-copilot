import base64
import json
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.adapters import ollama_adapter, uno_adapter
from app.config import settings
from app.db import get_db
from app.models import AuditEvent, ChatMessage, Document, DocumentVersion, Persona, ProjectWorkspace, ThemePreset, User
from app.schemas import (
    ChatMessageOut,
    ChatTurnRequest,
    CopilotSettingsOut,
    CopilotSettingsUpdate,
    DocumentOut,
    DocumentPlan,
    EditActionPlan,
    PersonaCreate,
    ThemePresetOut,
    ThemeSpec,
    WorkspaceCreate,
)
from app.security import (
    check_and_consume_quota,
    check_malicious_prompt,
    enforce_rate_limit,
    get_current_user,
    get_owned_document,
    require_role,
    validate_safe_uno_value,
)
from app.services.audit import log_audit
from app.services.diff_utils import compute_word_diff
from app.services.rag import retrieve_relevant_snippets
from app.services.skills import expand_slash_skill
from app.services.storage import safe_path, sha256_of

router = APIRouter(prefix="/api/v1/copilot", tags=["copilot"])


@router.get("/settings", response_model=CopilotSettingsOut)
def get_copilot_settings(current_user: User = Depends(get_current_user)):
    return CopilotSettingsOut(
        ollama_url=settings.OLLAMA_URL,
        ollama_model=settings.OLLAMA_MODEL,
        languagetool_url=settings.LANGUAGETOOL_URL,
        uno_host=settings.UNO_HOST,
        uno_port=settings.UNO_PORT,
    )


@router.put("/settings", response_model=CopilotSettingsOut)
def update_copilot_settings(
    payload: CopilotSettingsUpdate,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    old_ollama, old_lt = settings.OLLAMA_URL, settings.LANGUAGETOOL_URL
    if payload.ollama_model is not None:
        settings.OLLAMA_MODEL = payload.ollama_model
    if payload.ollama_url is not None:
        settings.OLLAMA_URL = payload.ollama_url
    if payload.languagetool_url is not None:
        settings.LANGUAGETOOL_URL = payload.languagetool_url
    try:
        settings.validate_local_privacy()
    except RuntimeError as exc:
        settings.OLLAMA_URL, settings.LANGUAGETOOL_URL = old_ollama, old_lt
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    log_audit(
        db,
        actor_id=current_user.id,
        action="copilot.settings_updated",
        details={"model": settings.OLLAMA_MODEL},
    )
    db.commit()
    return get_copilot_settings(current_user)


@router.get("/history", response_model=list[ChatMessageOut])
def get_chat_history(
    document_id: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(ChatMessage).filter(ChatMessage.user_id == current_user.id)
    if document_id:
        q = q.filter(ChatMessage.document_id == document_id)
    return q.order_by(ChatMessage.created_at.asc()).limit(100).all()


@router.post("/diff")
def preview_word_diff(payload: dict, current_user: User = Depends(get_current_user)):
    return compute_word_diff(str(payload.get("original", "")), str(payload.get("suggested", "")))


@router.get("/audit")
def get_audit_events(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AuditEvent)
    if current_user.role != "admin":
        q = q.filter(AuditEvent.actor_id == current_user.id)
    rows = q.order_by(AuditEvent.created_at.desc()).limit(50).all()
    return [
        {
            "id": r.id,
            "action": r.action,
            "document_id": r.document_id,
            "details": r.details_json,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/personas")
def list_personas(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    builtin = [
        {"id": "builtin-exec", "name": "Executive Writer", "description": "Crisp, board-ready business prose", "system_prompt": "Write in a crisp, executive business tone.", "default_model": settings.OLLAMA_MODEL},
        {"id": "builtin-acad", "name": "Academic Reviewer", "description": "Rigorous scholarly style and clarity", "system_prompt": "Use formal academic tone with clear logical structure.", "default_model": settings.OLLAMA_MODEL},
        {"id": "builtin-calc", "name": "Calc Formula Expert", "description": "Spreadsheet formulas and data summaries", "system_prompt": "Specialize in LibreOffice Calc formulas and tabular analysis.", "default_model": settings.OLLAMA_MODEL},
    ]
    custom = db.query(Persona).filter(Persona.owner_id == current_user.id).order_by(Persona.created_at.desc()).all()
    return builtin + [{"id": p.id, "name": p.name, "description": p.description, "system_prompt": p.system_prompt, "default_model": p.default_model} for p in custom]


@router.post("/personas", status_code=status.HTTP_201_CREATED)
def create_persona(
    payload: PersonaCreate,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    check_malicious_prompt(payload.system_prompt, current_user.id, None, db)
    p = Persona(
        owner_id=current_user.id,
        name=payload.name,
        description=payload.description,
        system_prompt=payload.system_prompt,
        default_model=payload.default_model,
    )
    db.add(p)
    log_audit(db, actor_id=current_user.id, action="persona.created", details={"name": p.name})
    db.commit()
    db.refresh(p)
    return {"id": p.id, "name": p.name, "description": p.description, "system_prompt": p.system_prompt, "default_model": p.default_model}


@router.get("/workspaces")
def list_workspaces(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(ProjectWorkspace).filter(ProjectWorkspace.owner_id == current_user.id).order_by(ProjectWorkspace.created_at.desc()).all()
    return [{"id": w.id, "name": w.name, "instructions": w.instructions, "pinned_doc_ids": w.pinned_doc_ids} for w in rows]


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    check_malicious_prompt(payload.instructions, current_user.id, None, db)
    w = ProjectWorkspace(
        owner_id=current_user.id,
        name=payload.name,
        instructions=payload.instructions,
        pinned_doc_ids=payload.pinned_doc_ids,
    )
    db.add(w)
    log_audit(db, actor_id=current_user.id, action="workspace.created", details={"name": w.name})
    db.commit()
    db.refresh(w)
    return {"id": w.id, "name": w.name, "instructions": w.instructions, "pinned_doc_ids": w.pinned_doc_ids}


def _resolve_persona_workspace_prefix(payload: ChatTurnRequest, user_id: str, db: Session) -> str:
    parts = []
    if payload.persona_id:
        builtin_map = {
            "builtin-exec": "Write in a crisp, executive business tone.",
            "builtin-acad": "Use formal academic tone with clear logical structure.",
            "builtin-calc": "Specialize in LibreOffice Calc formulas and tabular analysis.",
        }
        if payload.persona_id in builtin_map:
            parts.append(f"[Persona Instruction]: {builtin_map[payload.persona_id]}")
        else:
            p = db.query(Persona).filter(Persona.id == payload.persona_id, Persona.owner_id == user_id).first()
            if p:
                parts.append(f"[Persona '{p.name}']: {p.system_prompt}")
    if payload.workspace_id:
        w = db.query(ProjectWorkspace).filter(ProjectWorkspace.id == payload.workspace_id, ProjectWorkspace.owner_id == user_id).first()
        if w and w.instructions:
            parts.append(f"[Project Workspace '{w.name}']: {w.instructions}")
    return ("\n".join(parts) + "\n\n") if parts else ""


@router.get("/themes", response_model=list[ThemePresetOut])
def list_themes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(ThemePreset)
        .filter(ThemePreset.owner_id == current_user.id)
        .order_by(ThemePreset.created_at.desc())
        .all()
    )


@router.get("/themes/curated")
def list_curated_themes():
    """Built-in curated themes: Screenshot Default (Light/Dark), Ubuntu, macOS, and Microsoft Office."""
    return [
        ThemeSpec(
            name="Copilot Midnight (Default Dark)",
            description="High-contrast deep-slate dark UI with vibrant blue bubbles and teal apply button",
            bg_primary="#0F131A",
            bg_surface="#1E2430",
            border_color="#2D3545",
            text_primary="#ECEEF2",
            text_muted="#8B95A7",
            primary_color="#1D63D8",
            accent_color="#1E4D5C",
            symbol_style="colibre_dark",
            color_scheme="LibreOffice Dark",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="Copilot Daylight (Default Light)",
            description="High-contrast daylight workspace matching the Copilot UI in light mode",
            bg_primary="#F5F7FA",
            bg_surface="#FFFFFF",
            border_color="#D8E0EB",
            text_primary="#111827",
            text_muted="#6B7280",
            primary_color="#1D63D8",
            accent_color="#0F766E",
            symbol_style="colibre",
            color_scheme="LibreOffice",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="Ubuntu Yaru Dark",
            description="Ubuntu OS Yaru dark theme with Ubuntu orange & aubergine accents",
            bg_primary="#2C2C2C",
            bg_surface="#383838",
            border_color="#4A4A4A",
            text_primary="#F7F7F7",
            text_muted="#AEA79F",
            primary_color="#E95420",
            accent_color="#77216F",
            symbol_style="colibre_dark",
            color_scheme="LibreOffice Dark",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="Ubuntu Yaru Light",
            description="Ubuntu OS Yaru light theme with warm surfaces and orange accents",
            bg_primary="#F7F7F7",
            bg_surface="#FFFFFF",
            border_color="#DFDCD8",
            text_primary="#2C2C2C",
            text_muted="#6E6B68",
            primary_color="#E95420",
            accent_color="#77216F",
            symbol_style="breeze",
            color_scheme="LibreOffice",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="macOS Sonoma Dark",
            description="macOS dark workspace with Apple blue accents and Sukapura dark icons",
            bg_primary="#1E1E1E",
            bg_surface="#2C2C2E",
            border_color="#3A3A3C",
            text_primary="#FFFFFF",
            text_muted="#98989D",
            primary_color="#0A84FF",
            accent_color="#30D158",
            symbol_style="sukapura_dark",
            color_scheme="LibreOffice Dark",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="macOS Sonoma Light",
            description="macOS light workspace with Apple blue accents and Sukapura icons",
            bg_primary="#F5F5F7",
            bg_surface="#FFFFFF",
            border_color="#D1D1D6",
            text_primary="#1D1D1F",
            text_muted="#6E6E73",
            primary_color="#007AFF",
            accent_color="#28CD41",
            symbol_style="sukapura",
            color_scheme="LibreOffice",
            ui_mode="standard",
        ).model_dump(),
        ThemeSpec(
            name="Microsoft Office 365 Dark",
            description="Office 365 Dark theme + switches LibreOffice to Tabbed (Ribbon) UI",
            bg_primary="#1F1F1F",
            bg_surface="#2B2B2B",
            border_color="#3F3F3F",
            text_primary="#FFFFFF",
            text_muted="#A6A6A6",
            primary_color="#185ABD",
            accent_color="#107C10",
            symbol_style="colibre_dark",
            color_scheme="LibreOffice Dark",
            ui_mode="tabbed",
        ).model_dump(),
        ThemeSpec(
            name="Microsoft Office 365 Light",
            description="Office 365 Light theme + switches LibreOffice to Tabbed (Ribbon) UI",
            bg_primary="#F3F2F1",
            bg_surface="#FFFFFF",
            border_color="#E1DFDD",
            text_primary="#252423",
            text_muted="#605E5C",
            primary_color="#185ABD",
            accent_color="#107C10",
            symbol_style="colibre",
            color_scheme="LibreOffice",
            ui_mode="tabbed",
        ).model_dump(),
    ]


@router.post("/themes/save", response_model=ThemePresetOut, status_code=status.HTTP_201_CREATED)
def save_theme_preset(
    spec: ThemeSpec,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    preset = ThemePreset(
        owner_id=current_user.id,
        name=spec.name,
        description=spec.description,
        spec_json=spec.model_dump(),
    )
    db.add(preset)
    log_audit(db, actor_id=current_user.id, action="theme.created", details={"name": spec.name})
    db.commit()
    db.refresh(preset)
    return preset


@router.post("/themes/{theme_id}/apply/{doc_id}", response_model=DocumentOut)
def apply_theme_to_document(
    theme_id: str,
    doc_id: str,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    preset = db.query(ThemePreset).filter(ThemePreset.id == theme_id, ThemePreset.owner_id == current_user.id).first()
    if not preset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theme preset not found")
    cur_ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not cur_ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found")

    next_no = max((v.version_no for v in doc.versions), default=0) + 1
    next_path = safe_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id, next_no, doc.format)
    try:
        uno_adapter.apply_theme(cur_ver.file_path, next_path, preset.spec_json, kind=doc.format if doc.format in {"odt", "docx"} else "odt")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"UNO theme apply failed: {exc}")

    digest = sha256_of(next_path)
    new_ver = DocumentVersion(
        document_id=doc.id,
        version_no=next_no,
        file_path=str(next_path),
        sha256=digest,
        created_by=current_user.id,
        reason=f"theme:{preset.name}",
    )
    db.add(new_ver)
    db.flush()
    doc.current_version_id = new_ver.id
    log_audit(db, actor_id=current_user.id, action="theme.applied", document_id=doc.id, details={"theme": preset.name, "version_no": next_no})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/chat", response_model=ChatMessageOut)
async def copilot_chat(
    payload: ChatTurnRequest,
    current_user: User = Depends(require_role("admin", "editor", "reviewer")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f"chat:{current_user.id}", max_requests=30, window_sec=60)
    check_malicious_prompt(payload.message, current_user.id, payload.document_id, db)
    check_and_consume_quota(current_user, db)

    resolved_mode, expanded_msg, immediate = expand_slash_skill(payload.message, payload.mode)
    if immediate is not None:
        if payload.no_server_history:
            from datetime import datetime, timezone

            return ChatMessageOut(
                id="ephemeral-help",
                role="assistant",
                intent="chat",
                content=immediate,
                payload_json={"skill": "/help", "ephemeral": True},
                document_id=payload.document_id,
                version_id=None,
                created_at=datetime.now(timezone.utc),
            )
        msg_obj = ChatMessage(
            user_id=current_user.id,
            document_id=payload.document_id,
            role="assistant",
            intent="chat",
            content=immediate,
            payload_json={"skill": "/help"},
        )
        db.add(msg_obj)
        db.commit()
        db.refresh(msg_obj)
        return msg_obj

    intent = resolved_mode
    if intent == "auto":
        low = expanded_msg.lower()
        if any(k in low for k in ("theme", "palette", "color scheme", "font style")):
            intent = "create_theme"
        elif any(k in low for k in ("create a document", "write a document", "generate a", "draft a", "build a", "proposal", "report", "letter", "agenda")):
            intent = "generate_doc"
        elif payload.document_id and any(k in low for k in ("change", "edit", "replace", "update", "add ", "append", "rewrite", "fix", "make ")):
            intent = "edit_doc"
        else:
            intent = "chat"

    if not payload.no_server_history:
        db.add(
            ChatMessage(
                user_id=current_user.id,
                document_id=payload.document_id,
                role="user",
                intent=intent,
                content=payload.message,
                payload_json={},
            )
        )
        db.flush()

    target_model = payload.model_override or settings.OLLAMA_MODEL

    try:
        prefix = _resolve_persona_workspace_prefix(payload, current_user.id, db)
        snippets = retrieve_relevant_snippets(current_user.id, expanded_msg, db, top_k=3)
        rag_ctx = ""
        if snippets:
            rag_ctx = "\n\nRelevant workspace context:\n" + "\n".join(
                f"- [{s['document_title']}]: {s['snippet']}" for s in snippets
            )

        if intent == "generate_doc":
            plan, ms = await ollama_adapter.propose_document_plan(settings.OLLAMA_URL, target_model, prefix + expanded_msg + rag_ctx)
            reply = f"Proposed document blueprint: '{plan.title}' ({len(plan.blocks)} blocks). Grant permission to build."
            extra = {"plan": plan.model_dump(), "latency_ms": ms, "rag_sources": [s["document_title"] for s in snippets]}
        elif intent == "create_theme":
            theme, ms = await ollama_adapter.propose_theme(settings.OLLAMA_URL, target_model, prefix + expanded_msg)
            reply = f"Proposed theme '{theme.name}' ({theme.primary_color} / {theme.accent_color}, {theme.heading_font}). Grant permission to save."
            extra = {"theme": theme.model_dump(), "latency_ms": ms}
        elif intent == "edit_doc" and payload.document_id:
            doc = get_owned_document(payload.document_id, current_user, db)
            ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
            paragraphs = uno_adapter.list_paragraphs(ver.file_path)
            edit_plan, ms = await ollama_adapter.propose_edit_action(settings.OLLAMA_URL, target_model, prefix + expanded_msg, paragraphs)
            reply = f"Proposed edit ({edit_plan.action}): {edit_plan.summary}. Grant permission to apply."
            word_diff = compute_word_diff(edit_plan.expected_old, edit_plan.new_text) if edit_plan.new_text else None
            extra = {"edit_plan": edit_plan.model_dump(), "word_diff": word_diff, "document_id": doc.id, "latency_ms": ms}
        else:
            reply = await ollama_adapter.chat_reply(settings.OLLAMA_URL, target_model, prefix + expanded_msg + rag_ctx)
            extra = {"rag_sources": [s["document_title"] for s in snippets]} if snippets else {}
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    if payload.no_server_history:
        from datetime import datetime, timezone

        db.commit()  # commit quota consumption only; zero chat history stored on server
        return ChatMessageOut(
            id="ephemeral-reply",
            role="assistant",
            intent=intent,
            content=reply,
            payload_json={**extra, "ephemeral": True},
            document_id=payload.document_id,
            version_id=None,
            created_at=datetime.now(timezone.utc),
        )

    assistant_msg = ChatMessage(
        user_id=current_user.id,
        document_id=payload.document_id,
        role="assistant",
        intent=intent,
        content=reply,
        payload_json=extra,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg


@router.post("/chat/stream")
async def copilot_chat_stream(
    payload: ChatTurnRequest,
    current_user: User = Depends(require_role("admin", "editor", "reviewer")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f"chat:{current_user.id}", max_requests=30, window_sec=60)
    check_malicious_prompt(payload.message, current_user.id, payload.document_id, db)
    check_and_consume_quota(current_user, db)

    prefix = _resolve_persona_workspace_prefix(payload, current_user.id, db)
    snippets = retrieve_relevant_snippets(current_user.id, payload.message, db, top_k=3)
    rag_ctx = ""
    if snippets:
        rag_ctx = "\n\nRelevant workspace context:\n" + "\n".join(
            f"- [{s['document_title']}]: {s['snippet']}" for s in snippets
        )

    db.add(
        ChatMessage(
            user_id=current_user.id,
            document_id=payload.document_id,
            role="user",
            intent="chat",
            content=payload.message,
            payload_json={},
        )
    )
    db.commit()

    async def _event_gen():
        yield f"data: {json.dumps({'type': 'step', 'step': 1, 'total': 3, 'label': 'Inspecting workspace context'})}\n\n"
        final_content = ""
        latency_ms = 0
        async for ev in ollama_adapter.stream_chat_events(
            settings.OLLAMA_URL, settings.OLLAMA_MODEL, prefix + payload.message + rag_ctx
        ):
            if ev["type"] == "done":
                final_content = ev["content"]
                latency_ms = ev["latency_ms"]
                ev["rag_sources"] = [s["document_title"] for s in snippets]
            yield f"data: {json.dumps(ev)}\n\n"

        if final_content:
            db.add(
                ChatMessage(
                    user_id=current_user.id,
                    document_id=payload.document_id,
                    role="assistant",
                    intent="chat",
                    content=final_content,
                    payload_json={"latency_ms": latency_ms, "rag_sources": [s["document_title"] for s in snippets]},
                )
            )
            db.commit()

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


@router.post("/vision/extract")
async def vision_extract_to_plan(
    file: UploadFile = File(...),
    instruction: str = Form(default="Extract text and tables into a structured LibreOffice document."),
    vision_model: str = Form(default="llama3.2-vision"),
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f"vision:{current_user.id}", max_requests=10, window_sec=60)
    check_malicious_prompt(instruction, current_user.id, None, db)
    check_and_consume_quota(current_user, db)

    raw = await file.read()
    if len(raw) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Image exceeds MAX_UPLOAD_MB")
    b64 = base64.b64encode(raw).decode("ascii")

    try:
        plan, ms = await ollama_adapter.propose_plan_from_image(settings.OLLAMA_URL, vision_model, b64, instruction)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    log_audit(db, actor_id=current_user.id, action="copilot.vision_extract", details={"model": vision_model, "blocks": len(plan.blocks)})
    db.commit()
    return {"plan": plan.model_dump(), "latency_ms": ms}


@router.post("/research")
async def cited_workspace_research(
    payload: ChatTurnRequest,
    current_user: User = Depends(require_role("admin", "editor", "reviewer")),
    db: Session = Depends(get_db),
):
    enforce_rate_limit(f"research:{current_user.id}", max_requests=15, window_sec=60)
    check_malicious_prompt(payload.message, current_user.id, payload.document_id, db)
    check_and_consume_quota(current_user, db)

    snippets = retrieve_relevant_snippets(current_user.id, payload.message, db, top_k=5)
    citations = [{"source": s["document_title"], "snippet": s["snippet"]} for s in snippets]
    ctx_block = "\n".join(f"[{i+1}] ({c['source']}): {c['snippet']}" for i, c in enumerate(citations))
    prompt = f"Synthesize a clear, cited answer using [1], [2], etc. from these sources:\n{ctx_block}\n\nQuestion: {payload.message}"
    try:
        answer = await ollama_adapter.chat_reply(settings.OLLAMA_URL, settings.OLLAMA_MODEL, prompt)
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))

    log_audit(db, actor_id=current_user.id, action="copilot.research", details={"citations": len(citations)})
    db.commit()
    return {"answer": answer, "citations": citations}


@router.post("/documents/build", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def build_document_from_approved_plan(
    plan: DocumentPlan,
    theme_id: str | None = None,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    theme_dict = None
    if theme_id:
        preset = db.query(ThemePreset).filter(ThemePreset.id == theme_id, ThemePreset.owner_id == current_user.id).first()
        if preset:
            theme_dict = preset.spec_json

    doc_id = str(uuid.uuid4())
    dest = safe_path(settings.WORKSPACE_DIR, current_user.id, doc_id, 1, "odt")
    try:
        uno_adapter.build_document(dest, plan.model_dump(), theme=theme_dict, kind="odt")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"UNO document build failed: {exc}")

    digest = sha256_of(dest)
    doc = Document(id=doc_id, owner_id=current_user.id, title=plan.title[:255], format="odt")
    db.add(doc)
    db.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_no=1,
        file_path=str(dest),
        sha256=digest,
        created_by=current_user.id,
        reason="copilot_generated_blueprint",
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id

    db.add(
        ChatMessage(
            user_id=current_user.id,
            document_id=doc.id,
            version_id=ver.id,
            role="system",
            intent="generate_doc",
            content=f"Built '{doc.title}' (v1.odt) via UNO.",
            payload_json={"version_no": 1, "sha256": digest},
        )
    )
    log_audit(db, actor_id=current_user.id, action="copilot.document_built", document_id=doc.id, details={"title": doc.title, "sha256": digest})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/documents/{doc_id}/execute-plan", response_model=DocumentOut)
def execute_approved_edit_plan(
    doc_id: str,
    plan: EditActionPlan,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    validate_safe_uno_value(plan.new_text)
    validate_safe_uno_value(plan.replace_text)
    doc = get_owned_document(doc_id, current_user, db)
    cur_ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not cur_ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version not found")

    next_no = max((v.version_no for v in doc.versions), default=0) + 1
    next_path = safe_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id, next_no, doc.format)
    try:
        uno_adapter.execute_edit_plan(
            cur_ver.file_path,
            next_path,
            plan.model_dump(),
            kind=doc.format if doc.format in {"odt", "docx"} else "odt",
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"UNO edit plan failed: {exc}")

    digest = sha256_of(next_path)
    new_ver = DocumentVersion(
        document_id=doc.id,
        version_no=next_no,
        file_path=str(next_path),
        sha256=digest,
        created_by=current_user.id,
        reason=f"copilot_edit:{plan.action}",
    )
    db.add(new_ver)
    db.flush()
    doc.current_version_id = new_ver.id

    db.add(
        ChatMessage(
            user_id=current_user.id,
            document_id=doc.id,
            version_id=new_ver.id,
            role="system",
            intent="edit_doc",
            content=f"Permission granted & applied '{plan.summary}' -> v{next_no}.",
            payload_json={"version_no": next_no, "sha256": digest},
        )
    )
    log_audit(db, actor_id=current_user.id, action="copilot.edit_plan_executed", document_id=doc.id, details={"action": plan.action, "version_no": next_no})
    db.commit()
    db.refresh(doc)
    return doc
