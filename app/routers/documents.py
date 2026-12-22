import pathlib
import shutil
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.adapters import uno_adapter
from app.config import settings
from app.db import get_db
from app.models import Document, DocumentVersion, Template, User
from app.schemas import (
    DocumentOut,
    DocumentVersionOut,
    ExportResponse,
    FromTemplateRequest,
    ParagraphsResponse,
    RestoreResponse,
)
from app.security import get_current_user, get_owned_document, require_role
from app.services.audit import log_audit
from app.services.storage import safe_path, safe_pdf_path, sha256_of, validate_upload_extension

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.get("", response_model=list[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "admin":
        return db.query(Document).order_by(Document.created_at.desc()).all()
    return (
        db.query(Document)
        .filter(Document.owner_id == current_user.id)
        .order_by(Document.created_at.desc())
        .all()
    )


@router.post("/import", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def import_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    ext = validate_upload_extension(file.filename)
    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds MAX_UPLOAD_MB ({settings.MAX_UPLOAD_MB} MB)",
        )

    doc_id = str(uuid.uuid4())
    dest = safe_path(settings.WORKSPACE_DIR, current_user.id, doc_id, 1, ext)
    dest.write_bytes(content)
    digest = sha256_of(dest)

    doc_title = (title or pathlib.Path(file.filename or "untitled").stem)[:255]
    doc = Document(id=doc_id, owner_id=current_user.id, title=doc_title, format=ext)
    db.add(doc)
    db.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_no=1,
        file_path=str(dest),
        sha256=digest,
        created_by=current_user.id,
        reason="initial_import",
    )
    db.add(ver)
    db.flush()

    doc.current_version_id = ver.id
    log_audit(
        db,
        actor_id=current_user.id,
        action="document.import",
        document_id=doc.id,
        details={"version_no": 1, "sha256": digest, "format": ext},
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/from-template", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_from_template(
    payload: FromTemplateRequest,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    tpl = db.query(Template).filter(Template.name == payload.template_name).first()
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found")

    src = pathlib.Path(tpl.file_path)
    if not src.exists():
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Template file missing on disk")

    doc_id = str(uuid.uuid4())
    dest = safe_path(settings.WORKSPACE_DIR, current_user.id, doc_id, 1, tpl.doc_type)
    shutil.copy2(src, dest)
    digest = sha256_of(dest)

    doc = Document(
        id=doc_id,
        owner_id=current_user.id,
        title=payload.title or f"{tpl.name} document",
        format=tpl.doc_type,
    )
    db.add(doc)
    db.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_no=1,
        file_path=str(dest),
        sha256=digest,
        created_by=current_user.id,
        reason=f"from_template:{tpl.name}",
    )
    db.add(ver)
    db.flush()

    doc.current_version_id = ver.id
    log_audit(
        db,
        actor_id=current_user.id,
        action="document.from_template",
        document_id=doc.id,
        details={"template": tpl.name, "version_no": 1, "sha256": digest},
    )
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_owned_document(doc_id, current_user, db)


@router.get("/{doc_id}/versions", response_model=list[DocumentVersionOut])
def get_document_versions(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    return doc.versions


@router.get("/{doc_id}/paragraphs", response_model=ParagraphsResponse)
def get_document_paragraphs(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Current version not found")
    try:
        paragraphs = uno_adapter.list_paragraphs(ver.file_path)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LibreOffice UNO unavailable: {exc}",
        )
    return ParagraphsResponse(document_id=doc.id, version_no=ver.version_no, paragraphs=paragraphs)


@router.post("/{doc_id}/export", response_model=ExportResponse)
def export_document_pdf(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
    if not ver:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Current version not found")

    pdf_path = safe_pdf_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id)
    try:
        uno_adapter.export_pdf(ver.file_path, pdf_path)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LibreOffice UNO export failed: {exc}",
        )

    log_audit(
        db,
        actor_id=current_user.id,
        action="document.export_pdf",
        document_id=doc.id,
        details={"version_no": ver.version_no, "pdf_path": str(pdf_path)},
    )
    db.commit()
    return ExportResponse(document_id=doc.id, pdf_path=str(pdf_path), version_no=ver.version_no)


@router.get("/{doc_id}/export/download")
def download_exported_pdf(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    pdf_path = safe_pdf_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id)
    if not pdf_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PDF not exported yet")
    return FileResponse(path=str(pdf_path), media_type="application/pdf", filename=f"{doc.title}.pdf")


@router.post("/{doc_id}/restore/{version_id}", response_model=RestoreResponse)
def restore_document_version(
    doc_id: str,
    version_id: str,
    current_user: User = Depends(require_role("admin", "editor")),
    db: Session = Depends(get_db),
):
    doc = get_owned_document(doc_id, current_user, db)
    target = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.id == version_id, DocumentVersion.document_id == doc.id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target version not found")

    next_no = max((v.version_no for v in doc.versions), default=0) + 1
    dest = safe_path(settings.WORKSPACE_DIR, doc.owner_id, doc.id, next_no, doc.format)
    shutil.copy2(target.file_path, dest)
    digest = sha256_of(dest)

    new_ver = DocumentVersion(
        document_id=doc.id,
        version_no=next_no,
        file_path=str(dest),
        sha256=digest,
        created_by=current_user.id,
        reason=f"restore_from_v{target.version_no}",
    )
    db.add(new_ver)
    db.flush()

    doc.current_version_id = new_ver.id
    log_audit(
        db,
        actor_id=current_user.id,
        action="document.restore",
        document_id=doc.id,
        details={"restored_from_version_no": target.version_no, "new_version_no": next_no, "sha256": digest},
    )
    db.commit()
    return RestoreResponse(
        document_id=doc.id,
        restored_from_version_id=target.id,
        new_version_id=new_ver.id,
        version_no=next_no,
        sha256=digest,
    )
