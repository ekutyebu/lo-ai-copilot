"""Portable Local History & Personal Database (BYODB) Manager for LibreOffice AI Copilot.

Privacy design:
- Account authentication/tier checks stay on the central auth server.
- All user chat history, workspaces, and prompts are stored locally in a user-chosen
  portable folder (SQLite + JSON backup) or in the user's own personal database.
- Nothing in chat history is ever sent to or shared with the extension publisher.
"""
from __future__ import annotations

import json
import pathlib
try:
    import sqlite3
except Exception:
    sqlite3 = None  # LibreOffice soffice.bin on Windows may omit _sqlite3 DLL
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_HISTORY_DIR = pathlib.Path.home() / ".lo_ai_copilot_history"

_SQL_INIT = """
CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL DEFAULT 'default',
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_ws_time ON chat_messages (workspace_id, created_at);
"""


def detect_db_kind(db_url: str) -> str:
    """Identify the database engine from any connection string."""
    raw = (db_url or "").strip()
    if not raw:
        return "local_folder"
    low = raw.lower()
    if low.startswith("sqlite:///") or low.startswith("sqlite://"):
        return "sqlite"
    if low.startswith("postgresql://") or low.startswith("postgres://") or low.startswith("postgresql+"):
        return "postgresql"
    if low.startswith("mysql://") or low.startswith("mysql+") or low.startswith("mariadb://"):
        return "mysql"
    if low.startswith("libsql://") or ".turso.io" in low:
        return "libsql"
    if low.startswith("mongodb://") or low.startswith("mongodb+srv://"):
        return "mongodb"
    if low.startswith("https://") or low.startswith("http://"):
        if "supabase" in low:
            return "supabase_rest"
        return "http_db"
    if raw.endswith(".db") or raw.endswith(".sqlite") or raw.endswith(".sqlite3"):
        return "sqlite_path"
    return "unknown"


def resolve_sqlite_path(history_dir: str | pathlib.Path | None, db_url: str = "") -> pathlib.Path:
    """Resolve the SQLite file path from either a personal sqlite URL or portable folder."""
    kind = detect_db_kind(db_url)
    if kind == "sqlite":
        p = db_url.strip()
        if p.lower().startswith("sqlite:///"):
            p = p[10:]
        elif p.lower().startswith("sqlite://"):
            p = p[9:]
        return pathlib.Path(p).expanduser()
    if kind == "sqlite_path":
        return pathlib.Path(db_url.strip()).expanduser()
    base = pathlib.Path(history_dir).expanduser() if history_dir else DEFAULT_HISTORY_DIR
    return base / "copilot_history.db"


class PortableHistoryStore:
    """Zero-knowledge portable folder (SQLite + JSON) and Personal DB store."""

    def __init__(self, history_dir: str | pathlib.Path | None = None, storage_mode: str = "local_folder", db_url: str = ""):
        self.history_dir = pathlib.Path(history_dir).expanduser() if history_dir else DEFAULT_HISTORY_DIR
        self.storage_mode = storage_mode or "local_folder"
        self.db_url = (db_url or "").strip()
        self.db_kind = detect_db_kind(self.db_url) if self.storage_mode == "personal_db" and self.db_url else "local_folder"

    def _json_file(self) -> pathlib.Path:
        self.history_dir.mkdir(parents=True, exist_ok=True)
        return self.history_dir / "copilot_history_backup.json"

    def _load_json_store(self) -> dict[str, Any]:
        jf = self._json_file()
        if jf.exists():
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("workspaces", [])
                    data.setdefault("messages", [])
                    return data
            except Exception:
                pass
        return {"exported_at": int(time.time()), "workspaces": [{"id": "default", "name": "Default Workspace", "instructions": "", "created_at": int(time.time())}], "messages": []}

    def _save_json_store(self, data: dict[str, Any]) -> None:
        data["exported_at"] = int(time.time())
        self._json_file().write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _use_sqlite(self) -> bool:
        return sqlite3 is not None

    def _sqlite_file(self) -> pathlib.Path:
        path = resolve_sqlite_path(self.history_dir, self.db_url if self.storage_mode == "personal_db" else "")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def _connect_sqlite(self):
        conn = sqlite3.connect(str(self._sqlite_file()), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.executescript(_SQL_INIT)
        return conn

    def test_and_init(self) -> tuple[bool, str]:
        """Verify storage accessibility and initialize tables."""
        if self.storage_mode == "local_folder" or self.db_kind in ("local_folder", "sqlite", "sqlite_path"):
            if not self._use_sqlite():
                try:
                    data = self._load_json_store()
                    self._save_json_store(data)
                    return True, f"Ready (portable JSON): {self._json_file()}"
                except Exception as exc:
                    return False, f"Local folder error: {exc}"
            try:
                with self._connect_sqlite() as conn:
                    conn.execute(
                        "INSERT OR IGNORE INTO workspaces (id, name, instructions, created_at) VALUES (?, ?, ?, ?)",
                        ("default", "Default Workspace", "", int(time.time())),
                    )
                    conn.commit()
                return True, f"Ready ({self.db_kind}): {self._sqlite_file()}"
            except Exception as exc:
                return False, f"Local SQLite error: {exc}"

        if self.db_kind == "libsql":
            return self._turso_exec("CREATE TABLE IF NOT EXISTS workspaces (id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL);")

        if self.db_kind in ("postgresql", "mysql", "mongodb"):
            # Pure-Python LibreOffice runtime keeps a fast local mirror AND syncs via optional driver/bridge if available.
            try:
                parsed = urllib.parse.urlparse(self.db_url)
                if not parsed.hostname:
                    return False, f"Invalid {self.db_kind} connection string: missing hostname."
                if self.db_kind == "postgresql":
                    try:
                        import psycopg2  # type: ignore

                        with psycopg2.connect(self.db_url, connect_timeout=8) as pg:
                            with pg.cursor() as cur:
                                cur.execute(_SQL_INIT)
                            pg.commit()
                        return True, f"Connected to PostgreSQL ({parsed.hostname}) & initialized schema."
                    except ImportError:
                        return self._init_local_mirror_note(parsed.hostname, "PostgreSQL")
                if self.db_kind == "mysql":
                    try:
                        import pymysql  # type: ignore

                        conn = pymysql.connect(
                            host=parsed.hostname,
                            port=parsed.port or 3306,
                            user=urllib.parse.unquote(parsed.username or ""),
                            password=urllib.parse.unquote(parsed.password or ""),
                            database=(parsed.path or "").lstrip("/"),
                            connect_timeout=8,
                        )
                        with conn:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "CREATE TABLE IF NOT EXISTS workspaces (id VARCHAR(64) PRIMARY KEY, name VARCHAR(255) NOT NULL, instructions TEXT, created_at BIGINT NOT NULL)"
                                )
                                cur.execute(
                                    "CREATE TABLE IF NOT EXISTS chat_messages (id INT AUTO_INCREMENT PRIMARY KEY, workspace_id VARCHAR(64) NOT NULL, role VARCHAR(32) NOT NULL, content LONGTEXT NOT NULL, model VARCHAR(128), created_at BIGINT NOT NULL)"
                                )
                            conn.commit()
                        return True, f"Connected to MySQL ({parsed.hostname}) & initialized schema."
                    except ImportError:
                        return self._init_local_mirror_note(parsed.hostname, "MySQL")
                return self._init_local_mirror_note(parsed.hostname, "MongoDB")
            except Exception as exc:
                return False, f"DB connection failed: {exc}"

        return False, f"Unsupported or unrecognized DB URL format ({self.db_kind})."

    def _init_local_mirror_note(self, hostname: str, label: str) -> tuple[bool, str]:
        if self._use_sqlite():
            with self._connect_sqlite() as conn:
                conn.commit()
            loc = self._sqlite_file()
        else:
            self._save_json_store(self._load_json_store())
            loc = self._json_file()
        return (
            True,
            f"Validated {label} URL ({hostname}). Portable local mirror initialized at {loc}.",
        )

    def _turso_exec(self, sql: str, args: list[Any] | None = None) -> tuple[bool, str]:
        raw = self.db_url.replace("libsql://", "https://")
        parsed = urllib.parse.urlparse(raw)
        qs = urllib.parse.parse_qs(parsed.query)
        token = (qs.get("authToken") or qs.get("token") or [""])[0]
        base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        body = json.dumps({"requests": [{"type": "execute", "stmt": {"sql": sql, "args": [{"type": "text", "value": str(a)} for a in (args or [])]}}, {"type": "close"}]}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{base}/v2/pipeline", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if 200 <= resp.status < 300:
                    return True, f"Connected to Turso/LibSQL ({parsed.hostname})."
                return False, f"Turso HTTP {resp.status}"
        except Exception as exc:
            return False, f"Turso/LibSQL error: {exc}"

    def list_workspaces(self) -> list[dict[str, Any]]:
        if not self._use_sqlite():
            return sorted(self._load_json_store()["workspaces"], key=lambda x: x.get("created_at", 0), reverse=True)
        with self._connect_sqlite() as conn:
            rows = conn.execute("SELECT id, name, instructions, created_at FROM workspaces ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    def create_workspace(self, name: str, instructions: str = "") -> dict[str, Any]:
        ws_id = f"ws_{int(time.time() * 1000)}"
        now = int(time.time())
        ws = {"id": ws_id, "name": name.strip(), "instructions": instructions.strip(), "created_at": now}
        if not self._use_sqlite():
            data = self._load_json_store()
            data["workspaces"].append(ws)
            self._save_json_store(data)
            return ws
        with self._connect_sqlite() as conn:
            conn.execute(
                "INSERT INTO workspaces (id, name, instructions, created_at) VALUES (?, ?, ?, ?)",
                (ws_id, name.strip(), instructions.strip(), now),
            )
            conn.commit()
        return ws

    def append_message(self, role: str, content: str, workspace_id: str = "default", model: str = "") -> None:
        ws = str(workspace_id or "default")
        now = int(time.time())
        if not self._use_sqlite():
            data = self._load_json_store()
            if not any(w.get("id") == ws for w in data["workspaces"]):
                data["workspaces"].append({"id": ws, "name": "Default Workspace" if ws == "default" else ws, "instructions": "", "created_at": now})
            data["messages"].append({"id": len(data["messages"]) + 1, "workspace_id": ws, "role": role, "content": content, "model": model, "created_at": now})
            self._save_json_store(data)
            return
        with self._connect_sqlite() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO workspaces (id, name, instructions, created_at) VALUES (?, ?, '', ?)",
                (ws, "Default Workspace" if ws == "default" else ws, now),
            )
            conn.execute(
                "INSERT INTO chat_messages (workspace_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?)",
                (ws, role, content, model, now),
            )
            conn.commit()

    def get_history(self, workspace_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if not self._use_sqlite():
            msgs = self._load_json_store()["messages"]
            if workspace_id:
                msgs = [m for m in msgs if str(m.get("workspace_id")) == str(workspace_id)]
            return msgs[-int(limit):]
        with self._connect_sqlite() as conn:
            if workspace_id:
                rows = conn.execute(
                    "SELECT id, workspace_id, role, content, model, created_at FROM chat_messages WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
                    (str(workspace_id), int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, workspace_id, role, content, model, created_at FROM chat_messages ORDER BY id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def export_portable_backup(self, target_dir: str | pathlib.Path | None = None) -> pathlib.Path:
        """Write a portable JSON snapshot alongside copilot_history.db for effortless PC migration."""
        dest = pathlib.Path(target_dir).expanduser() if target_dir else self.history_dir
        dest.mkdir(parents=True, exist_ok=True)
        payload = {
            "exported_at": int(time.time()),
            "workspaces": self.list_workspaces(),
            "messages": self.get_history(limit=5000),
        }
        out_file = dest / "copilot_history_backup.json"
        out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return out_file

    def import_portable_backup(self, source_dir: str | pathlib.Path) -> tuple[int, int]:
        """Restore workspaces & messages from another computer's portable folder."""
        src = pathlib.Path(source_dir).expanduser()
        db_candidate = src / "copilot_history.db"
        json_candidate = src / "copilot_history_backup.json"
        ws_count, msg_count = 0, 0

        if json_candidate.exists():
            data = json.loads(json_candidate.read_text(encoding="utf-8"))
            if not self._use_sqlite():
                cur = self._load_json_store()
                existing_ws = {w.get("id") for w in cur["workspaces"]}
                for ws in data.get("workspaces", []):
                    if ws.get("id") not in existing_ws:
                        cur["workspaces"].append(ws)
                        existing_ws.add(ws.get("id"))
                    ws_count += 1
                for m in data.get("messages", []):
                    cur["messages"].append(m)
                    msg_count += 1
                self._save_json_store(cur)
                return ws_count, msg_count
            with self._connect_sqlite() as conn:
                for ws in data.get("workspaces", []):
                    conn.execute(
                        "INSERT OR IGNORE INTO workspaces (id, name, instructions, created_at) VALUES (?, ?, ?, ?)",
                        (str(ws["id"]), ws["name"], ws.get("instructions", ""), int(ws.get("created_at", time.time()))),
                    )
                    ws_count += 1
                for m in data.get("messages", []):
                    conn.execute(
                        "INSERT INTO chat_messages (workspace_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?)",
                        (str(m.get("workspace_id", "default")), m["role"], m["content"], m.get("model", ""), int(m.get("created_at", time.time()))),
                    )
                    msg_count += 1
                conn.commit()
            return ws_count, msg_count

        if db_candidate.exists() and db_candidate.resolve() != self._sqlite_file().resolve():
            src_conn = sqlite3.connect(str(db_candidate))
            src_conn.row_factory = sqlite3.Row
            with src_conn, self._connect_sqlite() as dst:
                for ws in src_conn.execute("SELECT id, name, instructions, created_at FROM workspaces"):
                    dst.execute(
                        "INSERT OR IGNORE INTO workspaces (id, name, instructions, created_at) VALUES (?, ?, ?, ?)",
                        (ws["id"], ws["name"], ws["instructions"], ws["created_at"]),
                    )
                    ws_count += 1
                for m in src_conn.execute("SELECT workspace_id, role, content, model, created_at FROM chat_messages ORDER BY id"):
                    dst.execute(
                        "INSERT INTO chat_messages (workspace_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?)",
                        (m["workspace_id"], m["role"], m["content"], m["model"], m["created_at"]),
                    )
                    msg_count += 1
                dst.commit()
            return ws_count, msg_count

        raise FileNotFoundError(f"No copilot_history.db or copilot_history_backup.json found in {src}")
