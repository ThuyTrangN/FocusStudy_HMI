from dataclasses import dataclass
from pathlib import Path
import os

@dataclass(frozen=True)
class Settings:
    db: Path
    docs: Path
    models: Path
    origins: tuple[str, ...]

    @classmethod
    def load(cls):
        return cls(Path(os.getenv("FOCUSSTUDY_DB", "data/study.sqlite3")),
                   Path(os.getenv("FOCUSSTUDY_DOCS", "data/documents")),
                   Path(os.getenv("FOCUSSTUDY_MODELS", "models")),
                   tuple(x.strip() for x in os.getenv("FOCUSSTUDY_ALLOWED_ORIGINS", "http://localhost:8082").split(",")))
