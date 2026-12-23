import pathlib
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.config import settings
from app.routers import auth, changes, copilot, documents


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_local_privacy()
    yield


app = FastAPI(
    title="LibreOffice AI Copilot API",
    description="Local-first AI assistant and document automation API for LibreOffice with human-in-the-loop approval.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/v1/auth"):
        response.headers["Cache-Control"] = "no-store"
    return response

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(changes.router)
app.include_router(copilot.router)

_UI_FILE = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "index.html"


@app.get("/", include_in_schema=False)
def serve_ui():
    return FileResponse(str(_UI_FILE))


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
