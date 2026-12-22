"""UNO adapter: the ONLY module in the application allowed to talk to LibreOffice UNO."""
import json
import pathlib
import subprocess
import threading

from app.config import settings

_lock = threading.Lock()
_WORKER_PATH = pathlib.Path(__file__).with_name("uno_worker.py").resolve()


def _run_worker(payload: dict, timeout_sec: int = 30) -> dict:
    """Run UNO operation under a global lock. Uses in-process uno if available, else LO Python."""
    with _lock:
        try:
            import uno  # noqa: F401
            # In-process execution (Ubuntu/WSL2 with python3-uno)
            from app.adapters import uno_worker

            desktop = uno_worker.connect(payload["host"], payload["port"])
            action = payload["action"]
            if action == "build_document":
                return uno_worker.build_document_from_plan(
                    desktop,
                    payload["plan"],
                    payload.get("theme"),
                    payload["out_path"],
                    payload.get("kind", "odt"),
                )
            doc = uno_worker.open_doc(desktop, payload["path"])
            try:
                if action == "list_paragraphs":
                    return uno_worker.list_paragraphs(doc)
                if action == "replace_and_save":
                    uno_worker.replace_paragraph(
                        doc,
                        int(payload["index"]),
                        payload["expected_old"],
                        payload["new_text"],
                    )
                    uno_worker.save_as(doc, payload["out_path"], payload.get("kind", "odt"))
                    return {"replaced": True, "out_path": payload["out_path"]}
                if action == "apply_theme":
                    uno_worker.apply_theme_to_doc(doc, payload["theme"])
                    uno_worker.save_as(doc, payload["out_path"], payload.get("kind", "odt"))
                    return {"themed": True, "out_path": payload["out_path"]}
                if action == "execute_edit_plan":
                    plan = payload["plan"]
                    act = plan["action"]
                    if act == "replace_paragraph":
                        uno_worker.replace_paragraph(doc, int(plan.get("paragraph_index", 0)), plan.get("expected_old", ""), plan.get("new_text", ""))
                    elif act == "append_paragraph":
                        from com.sun.star.text.ControlCharacter import PARAGRAPH_BREAK
                        cursor = doc.Text.createTextCursor()
                        cursor.gotoEnd(False)
                        doc.Text.insertControlCharacter(cursor, PARAGRAPH_BREAK, False)
                        doc.Text.insertString(cursor, plan.get("new_text", ""), False)
                    elif act == "find_replace":
                        desc = doc.createReplaceDescriptor()
                        desc.SearchString = plan.get("find_text", "")
                        desc.ReplaceString = plan.get("replace_text", "")
                        doc.replaceAll(desc)
                    uno_worker.save_as(doc, payload["out_path"], payload.get("kind", "odt"))
                    return {"edited": True, "action": act, "out_path": payload["out_path"]}
                if action == "export_pdf":
                    uno_worker.save_as(doc, payload["out_path"], "pdf")
                    return {"exported": True, "out_path": payload["out_path"]}
                if action == "save_as":
                    uno_worker.save_as(doc, payload["out_path"], payload["kind"])
                    return {"saved": True, "out_path": payload["out_path"]}
                raise ValueError(f"Unknown UNO action: {action}")
            finally:
                doc.close(True)
        except ImportError:
            lo_python = pathlib.Path(settings.LO_PYTHON_PATH)
            if not lo_python.exists():
                raise RuntimeError(
                    f"LibreOffice Python not found at '{lo_python}'. Install LibreOffice or set LO_PYTHON_PATH in .env."
                )
            proc = subprocess.run(
                [str(lo_python), str(_WORKER_PATH)],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            output = (proc.stdout or "").strip()
            if not output:
                raise RuntimeError(f"UNO worker failed (exit {proc.returncode}): {proc.stderr.strip()}")
            data = json.loads(output.splitlines()[-1])
            if not data.get("ok"):
                raise RuntimeError(data.get("error", "Unknown UNO error"))
            return data["result"]


def list_paragraphs(path: pathlib.Path | str) -> list[dict]:
    return _run_worker(
        {
            "action": "list_paragraphs",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "path": str(pathlib.Path(path).resolve()),
        }
    )


def replace_paragraph_and_save(
    source_path: pathlib.Path | str,
    out_path: pathlib.Path | str,
    index: int,
    expected_old: str,
    new_text: str,
    kind: str = "odt",
) -> dict:
    return _run_worker(
        {
            "action": "replace_and_save",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "path": str(pathlib.Path(source_path).resolve()),
            "out_path": str(pathlib.Path(out_path).resolve()),
            "index": index,
            "expected_old": expected_old,
            "new_text": new_text,
            "kind": kind,
        }
    )


def export_pdf(source_path: pathlib.Path | str, out_path: pathlib.Path | str) -> dict:
    return _run_worker(
        {
            "action": "export_pdf",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "path": str(pathlib.Path(source_path).resolve()),
            "out_path": str(pathlib.Path(out_path).resolve()),
        }
    )


def build_document(out_path: pathlib.Path | str, plan: dict, theme: dict | None = None, kind: str = "odt") -> dict:
    return _run_worker(
        {
            "action": "build_document",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "out_path": str(pathlib.Path(out_path).resolve()),
            "plan": plan,
            "theme": theme,
            "kind": kind,
        }
    )


def apply_theme(source_path: pathlib.Path | str, out_path: pathlib.Path | str, theme: dict, kind: str = "odt") -> dict:
    return _run_worker(
        {
            "action": "apply_theme",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "path": str(pathlib.Path(source_path).resolve()),
            "out_path": str(pathlib.Path(out_path).resolve()),
            "theme": theme,
            "kind": kind,
        }
    )


def execute_edit_plan(source_path: pathlib.Path | str, out_path: pathlib.Path | str, plan: dict, kind: str = "odt") -> dict:
    return _run_worker(
        {
            "action": "execute_edit_plan",
            "host": settings.UNO_HOST,
            "port": settings.UNO_PORT,
            "path": str(pathlib.Path(source_path).resolve()),
            "out_path": str(pathlib.Path(out_path).resolve()),
            "plan": plan,
            "kind": kind,
        }
    )
