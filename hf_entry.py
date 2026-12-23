"""Hugging Face Spaces entrypoint: boots Ollama (llama3.2:1b) + Neon DB + FastAPI on :7860."""
import os
import pathlib
import shutil
import subprocess
import threading
import time
import urllib.request

import uvicorn

try:
    import gradio as gr
    import spaces  # type: ignore

    @spaces.GPU
    def _hf_zerogpu_chat_status(prompt: str = "ping") -> str:
        return f"LibreOffice AI Copilot API + Ollama ready ({prompt})"
except Exception:
    gr = None  # type: ignore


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
        ["bash", "-lc", f"curl -fsSL https://ollama.com/install.sh | OLLAMA_INSTALL_DIR={bin_dir} sh || (curl -fsSL https://github.com/ollama/ollama/releases/latest/download/ollama-linux-amd64.tgz -o /tmp/o.tgz && tar -xzf /tmp/o.tgz -C {bin_dir})"],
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


if __name__ == "__main__":
    os.environ.setdefault("OLLAMA_URL", "http://127.0.0.1:11434")
    os.environ.setdefault("OLLAMA_MODEL", "llama3.2:1b")
    threading.Thread(target=_boot_ollama_and_pull, daemon=True).start()
    subprocess.run(["alembic", "upgrade", "head"], check=False)
    subprocess.run(["python", "-m", "app.seed"], check=False)
    port = int(os.environ.get("PORT", "7860"))
    from app.main import app as fastapi_app
    if gr is not None:
        with gr.Blocks(title="LibreOffice AI Copilot API") as _demo:
            gr.Markdown("# LibreOffice AI Copilot API + Ollama")
            out = gr.Textbox(label="Status")
            gr.Button("Check ZeroGPU").click(_hf_zerogpu_chat_status, outputs=out)
        fastapi_app = gr.mount_gradio_app(fastapi_app, _demo, path="/gradio")
    uvicorn.run(fastapi_app, host="0.0.0.0", port=port)
