# Windows Local Setup & LibreOffice Extensions Store Guide

## 1. Zero-Docker Windows Setup (Free & Lightweight)

### A. PostgreSQL 18 (Already Running on Your Machine)
Create the `copilot` role and database in **pgAdmin 4** or `psql`:
```sql
CREATE USER copilot WITH PASSWORD 'copilot';
CREATE DATABASE copilot OWNER copilot;
```
Then copy `.env.example` to `.env`, and run:
```powershell
.\.venv\Scripts\Activate.ps1
alembic revision --autogenerate -m "initial_schema"
alembic upgrade head
python -m app.seed
```

### B. Install LibreOffice, Ollama & LanguageTool (Native Windows)
```powershell
# 1. LibreOffice (includes soffice.exe + UNO Python)
winget install TheDocumentFoundation.LibreOffice

# 2. Ollama (local AI)
winget install Ollama.Ollama
ollama pull llama3.2:1b

# 3. Java JRE (for self-hosted LanguageTool)
winget install EclipseAdoptium.Temurin.21.JRE
```
Download the LanguageTool desktop/server ZIP from `https://languagetool.org/download/LanguageTool-stable.zip`, extract it to `tools/LanguageTool/`, and run:
```powershell
# Terminal 1: LanguageTool (port 8081)
java -cp .\tools\LanguageTool\languagetool-server.jar org.languagetool.server.HTTPServer --port 8081

# Terminal 2: LibreOffice Headless UNO (port 2002, isolated profile)
& "C:\Program Files\LibreOffice\program\soffice.exe" --headless --invisible --norestore -env:UserInstallation=file:///C:/temp/lo_profile_api --accept="socket,host=127.0.0.1,port=2002;urp;"

# Terminal 3: FastAPI Backend (port 8000)
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload
```

---

## 2. Installing & Publishing the `.oxt` Extension

### Build the `.oxt` Package
```powershell
.\scripts\build_oxt.ps1
# Output: dist\lo-ai-copilot-1.0.0.oxt
```

### Test Locally in LibreOffice (Windows)
1. Open **LibreOffice Writer**.
2. Go to **Tools -> Extension Manager -> Add...**
3. Select `dist\lo-ai-copilot-1.0.0.oxt`, accept the MIT license, and restart LibreOffice.
4. You will see the **AI Copilot** menu and toolbar buttons (**AI Rewrite**, **Proofread**).

### Publish to LibreOffice Extensions Store (`extensions.libreoffice.org`)
1. Create an account at `https://extensions.libreoffice.org/`.
2. Click **Submit an Extension**.
3. Upload `dist/lo-ai-copilot-1.0.0.oxt` (contains `description.xml`, `META-INF/manifest.xml`, `LICENSE`, `Addons.xcu`, `ProtocolHandler.xcu`, and `src/copilot_extension.py`).
4. Add screenshots, category (*Writer / Productivity*), and compatibility tags (LibreOffice 7.x / 24.x / 25.x).
