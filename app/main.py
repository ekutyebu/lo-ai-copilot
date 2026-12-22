from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.config import settings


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


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}
