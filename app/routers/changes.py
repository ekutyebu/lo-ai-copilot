import pathlib
import shutil
import tempfile
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.adapters import languagetool_adapter, ollama_adapter, uno_adapter
from app.config import settings
from app.db import get_db
from app.models import AISuggestion, DocumentVersion, EditRequest, ReviewDecision, ToolCall, User
from app.schemas import (
    AISuggestRequest,
    AISuggestResponse,
    ApplyResponse,
    ProofreadRequest,
    ProofreadResponse,
    ReviewRequest,
    ReviewResponse,
)
from app.security import check_malicious_prompt, get_owned_document, require_role
from app.services.audit import log_audit
from app.services.storage import safe_path, sha256_of

router = APIRouter(prefix="/api/v1/documents/{doc_id}", tags=["changes"])


@router.post("/ai/suggest", response_model=AISuggestResponse)
async def ai_suggest(
    doc_id: str,
    payload: AISuggestRequest,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    check_malicious_prompt(payload.instruction, current_user.id, doc.id, db)

    ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Current version not found")

    try:
        paragraphs = uno_adapter.list_paragraphs(ver.file_path)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"UNO unavailable: {exc}")

    if payload.paragraph_index >= len(paragraphs):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paragraph index out of range")

    original_text = paragraphs[payload.paragraph_index]["text"]
    edit_req = EditRequest(
        document_id=doc.id,
        requested_by=current_user.id,
        instruction=payload.instruction,
        paragraph_indexes=[payload.paragraph_index],
        status="requested",
    )
    db.add(edit_req)
    db.flush()

    try:
        suggestion_data, raw_json, latency_ms = await ollama_adapter.propose_rewrite(
            url=settings.OLLAMA_URL,
            model=settings.OLLAMA_MODEL,
            instruction=payload.instruction,
            paragraph=original_text,
        )
    except RuntimeError as exc:
        db.add(
            ToolCall(
                edit_request_id=edit_req.id,
                provider="ollama",
                request_sanitized={"model": settings.OLLAMA_MODEL, "instruction": payload.instruction[:120]},
                response_sanitized={"error": str(exc)},
                status="error",
                latency_ms=0,
                mode="live",
            )
        )
        edit_req.status = "failed"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI unavailable, you can edit manually",
        )

    suggestion = AISuggestion(
        edit_request_id=edit_req.id,
        model=settings.OLLAMA_MODEL,
        original_text=original_text,
        suggested_text=suggestion_data.suggested_text,
        rationale=suggestion_data.rationale,
        raw_json=raw_json,
        status="proposed",
    )
    db.add(suggestion)
    db.flush()

    db.add(
        ToolCall(
            edit_request_id=edit_req.id,
            provider="ollama",
            request_sanitized={"model": settings.OLLAMA_MODEL, "paragraph_index": payload.paragraph_index},
            response_sanitized={"suggested_length": len(suggestion_data.suggested_text)},
            status="ok",
            latency_ms=latency_ms,
            mode="live",
        )
    )
    edit_req.status = "proposed"
    log_audit(
        db,
        actor_id=current_user.id,
        action="ai.suggest",
        document_id=doc.id,
        details={"suggestion_id": suggestion.id, "paragraph_index": payload.paragraph_index},
    )
    db.commit()

    return AISuggestResponse(
        edit_request_id=edit_req.id,
        suggestion_id=suggestion.id,
        paragraph_index=payload.paragraph_index,
        original_text=original_text,
        suggested_text=suggestion.suggested_text,
        rationale=suggestion.rationale,
        status=suggestion.status,
        model=suggestion.model,
    )


@router.post("/proofread", response_model=ProofreadResponse)
async def proofread_document_text(
    doc_id: str,
    payload: ProofreadRequest,
    current_user: User = Depends(require_role("admin", "editor", "reviewer")),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    result, latency_ms = await languagetool_adapter.check_text(
        url=settings.LANGUAGETOOL_URL,
        text=payload.text,
        lang=payload.language,
    )
    db.add(
        ToolCall(
            edit_request_id=None,
            provider="languagetool",
            request_sanitized={"language": payload.language, "text_length": len(payload.text)},
            response_sanitized={"available": result["available"], "match_count": len(result["matches"])},
            status="ok" if result["available"] else "unavailable",
            latency_ms=latency_ms,
            mode="live",
        )
    )
    log_audit(
        db,
        actor_id=current_user.id,
        action="document.proofread",
        document_id=doc.id,
        details={"available": result["available"], "matches": len(result["matches"])},
    )
    db.commit()
    return ProofreadResponse(**result)


@router.post("/changes/{change_id}/review", response_model=ReviewResponse)
def review_change(
    doc_id: str,
    change_id: str,
    payload: ReviewRequest,
    current_user: User = Depends(require_role("admin", "editor", "reviewer")),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    suggestion = (
        db.query(AISuggestion)
        .join(EditRequest, AISuggestion.edit_request_id == EditRequest.id)
        .filter(AISuggestion.id == change_id, EditRequest.document_id == doc.id)
        .first()
    )
    if not suggestion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found")
    if suggestion.status == "applied":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Suggestion has already been applied")

    new_status = "approved" if payload.decision == "approve" else "rejected"
    suggestion.status = new_status
    db.add(
        ReviewDecision(
            suggestion_id=suggestion.id,
            reviewer_id=current_user.id,
            decision=payload.decision,
            comment=payload.comment,
        )
    )
    log_audit(
        db,
        actor_id=current_user.id,
        action=f"change.{new_status}",
        document_id=doc.id,
        details={"suggestion_id": suggestion.id, "comment": payload.comment},
    )
    db.commit()
    return ReviewResponse(
        suggestion_id=suggestion.id,
        status=suggestion.status,
        decision=payload.decision,
        comment=payload.comment,
    )


@router.post("/changes/{change_id}/apply", response_model=ApplyResponse)
def apply_change(
    doc_id: str,
    change_id: str,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    # 1. Ownership & role already verified via dependencies
    doc = get_owned_document(doc_id, current_user, db)

    # 2. Load suggestion; reject with 409 if not approved or already applied (idempotent guard)
    suggestion = (
        db.query(AISuggestion)
        .join(EditRequest, AISuggestion.edit_request_id == EditRequest.id)
        .filter(AISuggestion.id == change_id, EditRequest.document_id == doc.id)
        .first()
    )
    if not suggestion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suggestion not found")
    if suggestion.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot apply suggestion with status '{suggestion.status}'. Must be 'approved'.",
        )

    edit_req = db.query(EditRequest).filter(EditRequest.id == suggestion.edit_request_id).first()
    current_ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not edit_req or not current_ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document version or edit request missing")

    next_no = max((v.version_no for v in doc.versions), default=0) + 1
    next_path = safe_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id, next_no, doc.format)
    paragraph_index = int(edit_req.paragraph_indexes[0]) if edit_req.paragraph_indexes else 0

    # 3. Copy current version to a temporary file (never edit v-current in place)
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=f".{doc.format}")
    tmp_path = pathlib.Path(tmp_name)
    try:
        import os

        os.close(tmp_fd)
        shutil.copy2(current_ver.file_path, tmp_path)

        # 4. Open copy with UNO, replace paragraph with expected_old check, save as v(N+1)
        uno_adapter.replace_paragraph_and_save(
            source_path=tmp_path,
            out_path=next_path,
            index=paragraph_index,
            expected_old=suggestion.original_text,
            new_text=suggestion.suggested_text,
            kind=doc.format if doc.format in {"odt", "docx"} else "odt",
        )
        digest = sha256_of(next_path)

        # 5. Atomic DB update
        new_ver = DocumentVersion(
            document_id=doc.id,
            version_no=next_no,
            file_path=str(next_path),
            sha256=digest,
            created_by=current_user.id,
            reason=f"applied_suggestion:{suggestion.id}",
        )
        db.add(new_ver)
        db.flush()

        doc.current_version_id = new_ver.id
        suggestion.status = "applied"
        edit_req.status = "applied"
        log_audit(
            db,
            actor_id=current_user.id,
            action="change.apply",
            document_id=doc.id,
            details={"suggestion_id": suggestion.id, "version_no": next_no, "sha256": digest},
        )
        db.commit()
        return ApplyResponse(
            document_id=doc.id,
            suggestion_id=suggestion.id,
            new_version_id=new_ver.id,
            version_no=next_no,
            sha256=digest,
            status=suggestion.status,
        )
    except HTTPException:
        db.rollback()
        if next_path.exists():
            next_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        db.rollback()
        if next_path.exists():
            next_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Failed to apply change via UNO: {exc}",
        )
    finally:
        tmp_path.unlink(missing_ok=True)
