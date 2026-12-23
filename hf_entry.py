"""Hugging Face Spaces entrypoint: boots Ollama (llama3.2:1b) + Neon DB + Gradio/FastAPI on :7860."""
import os
import pathlib
import shutil
import subprocess
import threading
import time
import urllib.request

import gradio as gr
import spaces  # type: ignore


@spaces.GPU
def _hf_zerogpu_chat_status(prompt: str = "ping") -> str:
    return f"LibreOffice AI Copilot API + Ollama ready ({prompt})"


@spaces.GPU(duration=120)
def ollama_chat(model: str, system_prompt: str, user_prompt: str, format_json: str = "") -> str:
    import json as _json

    payload: dict = {
        "model": model or os.environ.get("OLLAMA_MODEL", "llama3.2:1b"),
        "stream": False,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if format_json.strip():
        payload["format"] = _json.loads(format_json)
    data = _json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=110) as resp:
        res = _json.loads(resp.read().decode("utf-8"))
        return res["message"]["content"]


def _ensure_ollama() -> str:
    existing = shutil.which("ollama")
    if existing:
        return existing
    bin_dir = pathlib.Path("/tmp/ollama_bin")
    exe = bin_dir / "bin" / "ollama"
    if exe.exists():
        return str(exe)
    bin_dir.mkdir(parents=True, exist_ok=True)
    print("Installing Ollama Linux binary...")
    subprocess.run(
        ["bash", "-lc", f"curl -fsSL https://ollama.com/install.sh | OLLAMA_INSTALL_DIR={bin_dir} sh"],
        check=False,
    )
    if exe.exists():
        os.chmod(exe, 0o755)
        return str(exe)
    alt = bin_dir / "ollama"
    if alt.exists():
        os.chmod(alt, 0o755)
        return str(alt)
    raise RuntimeError("Ollama binary install failed")


def _boot_ollama_and_pull() -> None:
    try:
        ollama_bin = _ensure_ollama()
        env = dict(os.environ)
        env.setdefault("OLLAMA_HOST", "127.0.0.1:11434")
        env.setdefault("OLLAMA_MODELS", "/tmp/ollama_models")
        pathlib.Path(env["OLLAMA_MODELS"]).mkdir(parents=True, exist_ok=True)
        subprocess.Popen([ollama_bin, "serve"], env=env)
        for _ in range(30):
            try:
                with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(1)
        model = os.environ.get("OLLAMA_MODEL", "llama3.2:1b")
        print(f"Pulling Ollama model {model}...")
        subprocess.run([ollama_bin, "pull", model], env=env, check=False)
        print(f"Ollama ready with {model}.")
    except Exception as exc:
        print(f"Ollama boot warning: {exc}")


os.environ.setdefault("OLLAMA_URL", "http://127.0.0.1:11434")
os.environ.setdefault("OLLAMA_MODEL", "llama3.2:1b")

with gr.Blocks(title="LibreOffice AI Copilot API") as demo:
    gr.Markdown("# LibreOffice AI Copilot API + Ollama\nFastAPI endpoints are active at `/api/v1/...` and `/health`.")
    out = gr.Textbox(label="ZeroGPU Status")
    gr.Button("Check ZeroGPU").click(_hf_zerogpu_chat_status, outputs=out)
    gr.Interface(
        fn=ollama_chat,
        inputs=[gr.Textbox(label="model"), gr.Textbox(label="system"), gr.Textbox(label="user"), gr.Textbox(label="format")],
        outputs=gr.Textbox(label="response"),
        api_name="ollama_chat",
    )


if __name__ == "__main__":
    threading.Thread(target=_boot_ollama_and_pull, daemon=True).start()
    subprocess.run(["alembic", "upgrade", "head"], check=False)
    subprocess.run(["python", "-m", "app.seed"], check=False)

    from app.routers import auth, changes, copilot, documents

    # Launch Gradio on :7860 and attach all FastAPI routers onto Gradio's FastAPI app
    port = int(os.environ.get("PORT", "7860"))
    app_ref, _, _ = demo.launch(
        server_name="0.0.0.0",
        server_port=port,
        prevent_thread_lock=True,
    )
    fastapi_app = getattr(demo, "server", None) and getattr(demo.server, "app", None) or app_ref
    if fastapi_app is not None and hasattr(fastapi_app, "include_router"):
        fastapi_app.include_router(auth.router)
        fastapi_app.include_router(documents.router)
        fastapi_app.include_router(changes.router)
        fastapi_app.include_router(copilot.router)

        @fastapi_app.get("/health")
        def _health():
            return {"status": "ok"}

        # Keep Gradio catch-all routes at the end so /health and /api/v1/* match first
        routes = fastapi_app.router.routes
        catch_alls = [r for r in routes if "path:path" in str(getattr(r, "path", ""))]
        for r in catch_alls:
            routes.remove(r)
            routes.append(r)

    while True:
        time.sleep(60)
