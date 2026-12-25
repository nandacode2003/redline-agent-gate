"""Apply the SQL migrations: python -m redline_api.migrate"""

import os
import sys
from pathlib import Path

import psycopg

from redline.env import load_env, redact

FOLDER = Path(__file__).parent / "migrations"


def migrate(url: str) -> list[str]:
    applied = []
    with psycopg.connect(url, connect_timeout=30, autocommit=True) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {row[0] for row in connection.execute("SELECT name FROM schema_migrations")}
        for path in sorted(FOLDER.glob("*.sql")):
            if path.name in done:
                continue
            with connection.transaction():
                connection.execute(path.read_text(encoding="utf-8"))
                connection.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
    return applied


def main() -> None:
    load_env()
    url = os.environ.get("DATABASE_URL_DIRECT") or os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("DATABASE_URL_DIRECT is not set")
    try:
        applied = migrate(url)
    except psycopg.Error as error:
        sys.exit(redact(f"migration failed: {error}"))
    print("applied: " + (", ".join(applied) or "nothing new"))


if __name__ == "__main__":
    main()
