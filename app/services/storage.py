import hashlib
import pathlib
from fastapi import HTTPException, status

from app.config import settings


def safe_path(workspace: str, owner_id: str, doc_id: str, version_no: int, ext: str) -> pathlib.Path:
    """Generate a deterministic, path-traversal-safe file path inside workspace."""
    root = pathlib.Path(workspace).resolve()
    base = (root / str(owner_id) / str(doc_id)).resolve()
    base.mkdir(parents=True, exist_ok=True)
    clean_ext = ext.lower().lstrip(".")
    p = (base / f"v{version_no}.{clean_ext}").resolve()
    if not str(p).startswith(str(root)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path")
    return p


def safe_pdf_path(workspace: str, owner_id: str, doc_id: str) -> pathlib.Path:
    root = pathlib.Path(workspace).resolve()
    base = (root / str(owner_id) / str(doc_id)).resolve()
    base.mkdir(parents=True, exist_ok=True)
    p = (base / "final.pdf").resolve()
    if not str(p).startswith(str(root)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid export path")
    return p


def sha256_of(path: pathlib.Path | str) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def validate_upload_extension(filename: str | None) -> str:
    if not filename or "." not in filename:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Missing file extension")
    ext = filename.rsplit(".", 1)[-1].lower().strip()
    if ext not in settings.allowed_extensions_set:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported file type '.{ext}'. Allowed: {sorted(settings.allowed_extensions_set)}",
        )
    return ext
