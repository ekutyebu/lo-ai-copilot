"""Offline workspace RAG retriever (100% local, zero external APIs)."""
import re
from sqlalchemy.orm import Session

from app.adapters import uno_adapter
from app.models import Document, DocumentVersion


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z0-9]{3,}", text.lower())}


def retrieve_relevant_snippets(user_id: str, query: str, db: Session, top_k: int = 3) -> list[dict]:
    """Search user's owned documents and return top matching paragraph snippets."""
    q_tokens = _tokens(query)
    if not q_tokens:
        return []

    docs = db.query(Document).filter(Document.owner_id == user_id).order_by(Document.created_at.desc()).limit(10).all()
    scored: list[tuple[int, dict]] = []

    for doc in docs:
        if not doc.current_version_id:
            continue
        ver = db.query(DocumentVersion).filter(DocumentVersion.id == doc.current_version_id).first()
        if not ver:
            continue
        try:
            paragraphs = uno_adapter.list_paragraphs(ver.file_path)
        except Exception:
            continue
        for p in paragraphs:
            text = (p.get("text") or "").strip()
            if not text:
                continue
            overlap = len(q_tokens & _tokens(text))
            if overlap > 0:
                scored.append((overlap, {"document_title": doc.title, "snippet": text[:300], "score": overlap}))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:top_k]]
