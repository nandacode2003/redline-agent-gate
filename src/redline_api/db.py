"""Neon Postgres access."""

import hashlib
import json

import psycopg
from psycopg.types.json import Jsonb


class Repository:
    def __init__(self, url: str) -> None:
        self.url = url

    def _connect(self):
        return psycopg.connect(self.url, connect_timeout=20)

    def save_run(self, run: dict) -> dict:
        """Store one run. Posting the same run again changes nothing."""
        content = hashlib.sha256(json.dumps(run, sort_keys=True).encode()).hexdigest()
        version = run["version"]
        with self._connect() as connection, connection.cursor() as cursor:

            def one(sql: str, *values):
                cursor.execute(sql, values)
                row = cursor.fetchone()
                return row[0] if row else None

            suite = one(
                "INSERT INTO suites (name) VALUES (%s) ON CONFLICT (name) "
                "DO UPDATE SET name = EXCLUDED.name RETURNING id",
                run["suite"],
            )
            version_id = one(
                "INSERT INTO versions (suite_id, prompt_hash, tools_hash, model, run_version) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (suite_id, prompt_hash, tools_hash, model, run_version) "
                "DO UPDATE SET model = EXCLUDED.model RETURNING id",
                suite,
                version["prompt_hash"],
                version["tools_hash"],
                version["model"],
                version["run_version"],
            )
            run_id = one(
                "INSERT INTO runs (version_id, kind, trial, content_hash) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (content_hash) DO NOTHING RETURNING id",
                version_id,
                run["kind"],
                run["trial"],
                content,
            )
            if run_id is None:
                run_id = one("SELECT id FROM runs WHERE content_hash = %s", content)
                return {"run_id": run_id, "stored": 0}
            for result in run["results"]:
                case_ref = one(
                    "INSERT INTO cases (suite_id, case_id, input_hash, definition) "
                    "VALUES (%s, %s, %s, %s) ON CONFLICT (suite_id, case_id, input_hash) "
                    "DO UPDATE SET definition = EXCLUDED.definition RETURNING id",
                    suite,
                    result["case_id"],
                    result["case_input_hash"],
                    Jsonb(result["definition"]),
                )
                result_id = one(
                    "INSERT INTO case_results "
                    "(run_id, case_ref, baseline_key, trial, label, passed, grade) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    run_id,
                    case_ref,
                    result["baseline_key"],
                    run["trial"],
                    result["label"],
                    result["grade"]["passed"],
                    Jsonb(result["grade"]),
                )
                cursor.execute(
                    "INSERT INTO traces (case_result_id, trace) VALUES (%s, %s)",
                    (result_id, Jsonb(result["trace"])),
                )
        return {"run_id": run_id, "stored": len(run["results"])}

    def baseline(self, key: str) -> list[dict]:
        """The latest saved result of each trial for a content key."""
        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT DISTINCT ON (r.trial) r.trial, r.label, r.passed, r.grade, t.trace "
                "FROM case_results r "
                "JOIN runs ON runs.id = r.run_id AND runs.kind = 'baseline' "
                "JOIN traces t ON t.case_result_id = r.id "
                "WHERE r.baseline_key = %s ORDER BY r.trial, r.id DESC",
                (key,),
            )
            names = [column.name for column in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]
