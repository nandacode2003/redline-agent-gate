"""Loading .env and keeping its values out of messages."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

SECRET_NAMES = (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "DATABASE_URL",
    "DATABASE_URL_DIRECT",
    "CF_ACCOUNT_ID",
    "CF_GATEWAY_ID",
    "CF_AIG_TOKEN",
    "LANGSMITH_API_KEY",
    "SENTRY_DSN_API",
    "SENTRY_DSN_WEB",
    "REDLINE_INGEST_TOKEN",
)


def load_env(*starts: Path) -> Path | None:
    """Load the nearest .env at or above any start folder.

    Variables already set in the environment win.
    """
    for start in (*starts, Path.cwd()):
        folder = Path(start).resolve()
        for candidate in (folder, *folder.parents):
            path = candidate / ".env"
            if path.is_file():
                load_dotenv(path, override=False)
                return path
    return None


def redact(text: str) -> str:
    secrets = []
    for name in SECRET_NAMES:
        value = os.environ.get(name, "")
        if len(value) < 4:
            continue
        secrets.append(value)
        if "://" in value:
            parts = urlsplit(value)
            secrets += [p for p in (parts.hostname, parts.password, parts.username) if p]
    for secret in sorted(secrets, key=len, reverse=True):
        if len(secret) >= 4:
            text = text.replace(secret, "***")
    return text
