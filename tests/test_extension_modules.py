import pathlib
import sys
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "extension" / "src"))

from byok_providers import detect_provider  # noqa: E402
from local_history import PortableHistoryStore, detect_db_kind  # noqa: E402
from app.main import app  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.models import ChatMessage  # noqa: E402


def test_portable_history_folder_backup_and_restore(tmp_path):
    dir_a = tmp_path / "pc_old"
    dir_b = tmp_path / "pc_new"

    store_a = PortableHistoryStore(history_dir=dir_a, storage_mode="local_folder")
    ok, msg = store_a.test_and_init()
    assert ok, msg

    ws = store_a.create_workspace("Thesis Draft", "Academic tone")
    store_a.append_message("user", "Draft an abstract", workspace_id=ws["id"], model="llama3.2:1b")
    store_a.append_message("assistant", "Here is your abstract.", workspace_id=ws["id"], model="llama3.2:1b")

    backup_json = store_a.export_portable_backup()
    assert backup_json.exists()

    store_b = PortableHistoryStore(history_dir=dir_b, storage_mode="local_folder")
    ws_cnt, msg_cnt = store_b.import_portable_backup(dir_a)
    assert ws_cnt >= 2
    assert msg_cnt == 2

    restored_ws = store_b.list_workspaces()
    assert any(w["name"] == "Thesis Draft" for w in restored_ws)
    restored_msgs = store_b.get_history(workspace_id=ws["id"])
    assert len(restored_msgs) == 2
    assert restored_msgs[0]["content"] == "Draft an abstract"


def test_detect_db_kind_for_all_connection_strings():
    assert detect_db_kind("") == "local_folder"
    assert detect_db_kind("sqlite:///C:/Users/me/history.db") == "sqlite"
    assert detect_db_kind("postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=require") == "postgresql"
    assert detect_db_kind("mysql://user:pass@db.example.com:3306/copilot") == "mysql"
    assert detect_db_kind("libsql://my-db.turso.io?authToken=abc") == "libsql"
    assert detect_db_kind("mongodb+srv://user:pass@cluster0.mongodb.net/copilot") == "mongodb"


def test_byok_provider_auto_detection():
    assert detect_provider("sk-proj-123456")["provider"] == "openai"
    assert detect_provider("sk-ant-api03-abc")["provider"] == "anthropic"
    assert detect_provider("AIzaSyD123456")["provider"] == "gemini"
    assert detect_provider("gsk_123456789")["provider"] == "groq"
    assert detect_provider("sk-or-v1-12345")["provider"] == "openrouter"
    assert detect_provider("xai-123456")["provider"] == "xai"
    assert detect_provider("hf_123456")["provider"] == "huggingface"
    assert detect_provider("pplx-123456")["provider"] == "perplexity"
    assert detect_provider("", "http://localhost:11434")["provider"] == "ollama"
    assert detect_provider("custom-key", "https://api.deepseek.com/v1")["provider"] == "deepseek"


def test_zero_knowledge_no_server_history_chat(tmp_path):
    db_path = tmp_path / "zk_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json={"email": "zk_user@copilot.local", "password": "StrongPassword123!"},
            )
            assert reg.status_code in (201, 409)
            login = client.post(
                "/api/v1/auth/login",
                json={"email": "zk_user@copilot.local", "password": "StrongPassword123!"},
            )
            assert login.status_code == 200
            tok = login.json()["access_token"]

            res = client.post(
                "/api/v1/copilot/chat",
                headers={"Authorization": f"Bearer {tok}"},
                json={"message": "/help", "mode": "chat", "no_server_history": True},
            )
            assert res.status_code == 200
            assert res.json()["payload_json"]["ephemeral"] is True

            db = TestingSessionLocal()
            saved_count = db.query(ChatMessage).count()
            db.close()
            assert saved_count == 0
    finally:
        app.dependency_overrides.clear()
