# Open-Source LibreOffice AI Copilot & Document Automation API

A local-first AI assistant and document automation REST API for LibreOffice documents (Writer, Calc, Impress), featuring human-in-the-loop approval, immutable versioning, RBAC, local Ollama rewrites, self-hosted LanguageTool proofreading, and a LibreOffice `.oxt` extension.

## Core Principles
1. **Human Approval**: AI never edits files directly (`proposed -> approved -> applied`).
2. **No Dangerous Execution**: No shell commands, no macros (`MacroExecutionMode = NEVER_EXECUTE`), no arbitrary tool calls.
3. **Privacy (Local-First)**: Documents stay on `localhost` (`Ollama` + self-hosted `LanguageTool`).
4. **Versioning**: Original files are preserved; every approved change creates `v2`, `v3`, etc. with SHA-256 hashes and audit logs.
5. **Ownership**: Resource-level authorization and role-based access control (`admin`, `editor`, `reviewer`, `reader`).

## Quick Start (Windows Native - No Docker Required)
1. Copy `.env.example` to `.env` and set your `DATABASE_URL` and `JWT_SECRET`.
2. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Run database migrations:
   ```powershell
   alembic upgrade head
   ```
4. Start the API:
   ```powershell
   uvicorn app.main:app --reload
   ```
   Open http://localhost:8000/docs for Swagger UI.
