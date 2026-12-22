from urllib.parse import urlparse
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    DATABASE_URL: str = "postgresql+psycopg2://copilot:copilot@localhost:5432/copilot"
    JWT_SECRET: str = "change-me-to-a-long-random-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 120

    OLLAMA_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2:1b"
    LANGUAGETOOL_URL: str = "http://localhost:8081"

    UNO_HOST: str = "127.0.0.1"
    UNO_PORT: int = 2002
    LO_PYTHON_PATH: str = r"C:\Program Files\LibreOffice\program\python.exe"

    WORKSPACE_DIR: str = "./workspace"
    MAX_UPLOAD_MB: int = 10
    ALLOWED_EXTENSIONS: str = "odt,docx,ods,odp"

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {ext.strip().lower().lstrip(".") for ext in self.ALLOWED_EXTENSIONS.split(",") if ext.strip()}

    def validate_local_privacy(self) -> None:
        """Refuse public LanguageTool or non-local endpoints to enforce local-first privacy."""
        lt_host = (urlparse(self.LANGUAGETOOL_URL).hostname or "").lower()
        if "languagetool.org" in lt_host or lt_host not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError(
                f"Privacy violation: LANGUAGETOOL_URL must point to localhost/127.0.0.1, got {self.LANGUAGETOOL_URL}"
            )
        ol_host = (urlparse(self.OLLAMA_URL).hostname or "").lower()
        if ol_host not in {"localhost", "127.0.0.1", "::1", "host.docker.internal"}:
            raise RuntimeError(
                f"Privacy violation: OLLAMA_URL must point to localhost/127.0.0.1, got {self.OLLAMA_URL}"
            )


settings = Settings()
