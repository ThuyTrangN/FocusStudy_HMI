"""FocusStudy Core Configuration.

Defines runtime settings loaded from environment variables with sensible defaults
for local development and Docker Compose environments.
"""

from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True)
class Settings:
    """Application-wide settings."""

    db: Path
    docs: Path
    models: Path
    origins: tuple[str, ...]
    cookie_name: str = "auth_session"
    csrf_cookie_name: str = "csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    cookie_secure: bool = False
    session_ttl_seconds: int = 7 * 24 * 3600

    @classmethod
    def load(cls) -> "Settings":
        """Load settings from environment variables."""
        return cls(
            db=Path(os.getenv("FOCUSSTUDY_DB", "data/study.sqlite3")),
            docs=Path(os.getenv("FOCUSSTUDY_DOCS", "data/documents")),
            models=Path(os.getenv("FOCUSSTUDY_MODELS", "models")),
            origins=tuple(
                x.strip()
                for x in os.getenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082").split(",")
                if x.strip()
            ),
            cookie_name=os.getenv("FOCUSSTUDY_COOKIE_NAME", "auth_session"),
            csrf_cookie_name=os.getenv("FOCUSSTUDY_CSRF_COOKIE_NAME", "csrf_token"),
            csrf_header_name=os.getenv("FOCUSSTUDY_CSRF_HEADER_NAME", "X-CSRF-Token"),
            cookie_secure=os.getenv("FOCUSSTUDY_COOKIE_SECURE", "false").lower() in ("true", "1", "yes"),
            session_ttl_seconds=int(os.getenv("FOCUSSTUDY_SESSION_TTL_SECONDS", str(7 * 24 * 3600))),
        )
