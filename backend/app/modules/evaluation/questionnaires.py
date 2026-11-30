"""Versioned wording shared with participant UI via the authenticated catalogue."""
import json
from pathlib import Path
CATALOG = json.loads(Path(__file__).with_name("questionnaires.json").read_text(encoding="utf-8"))
CONSENT_VERSION = CATALOG["consent"]["version"]
