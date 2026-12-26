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
        # left out when absent, so runs stored before these fields keep their hash
        run = {k: v for k, v in run.items() if k not in ("report", "blame") or v is not None}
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
                "INSERT INTO runs (version_id, kind, trial, content_hash, report) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (content_hash) DO NOTHING RETURNING id",
                version_id,
                run["kind"],
                run["trial"],
                content,
                Jsonb(run["report"]) if "report" in run else None,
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
            if "blame" in run:
                cursor.execute(
                    "INSERT INTO blame_results (run_id, result) VALUES (%s, %s)",
                    (run_id, Jsonb(run["blame"])),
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

    def find_chats(self, keys: list[str]) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT trace FROM chats WHERE key = ANY(%s) ORDER BY key, trial", (keys,)
            )
            return [row[0] for row in rows]

    def save_chat(self, trace: dict) -> dict:
        """Keep the first chat written for a key and trial, and return the kept one."""
        slot = (trace["key"], trace["trial"])
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO chats (key, trial, trace) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                (*slot, Jsonb(trace)),
            )
            row = connection.execute(
                "SELECT trace FROM chats WHERE key = %s AND trial = %s", slot
            ).fetchone()
            return row[0]

    def quota(self, model: str, day: str) -> dict:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT requests, tokens FROM quota WHERE model = %s AND day = %s", (model, day)
            ).fetchone()
            return {"used": row[0], "tokens": row[1]} if row else {"used": 0, "tokens": 0}

    def quota_report(self, model: str, day: str, at_least: int, tokens: int) -> dict:
        """Add tokens, and raise the request count if a machine knows of more."""
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO quota (model, day, requests, tokens) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (model, day) DO UPDATE SET "
                "requests = GREATEST(quota.requests, EXCLUDED.requests), "
                "tokens = quota.tokens + EXCLUDED.tokens RETURNING requests, tokens",
                (model, day, at_least, tokens),
            ).fetchone()
            return {"used": row[0], "tokens": row[1]}

    def quota_grant(
        self, model: str, day: str, per_day: int, tokens_per_day: int | None, spacing: float, tokens: int
    ) -> dict:
        """Hand out one request, or refuse. The row lock makes this safe between machines."""
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO quota (model, day) VALUES (%s, %s) ON CONFLICT DO NOTHING", (model, day)
            )
            used, total, wait = connection.execute(
                "SELECT requests, tokens + %s, "
                "GREATEST(0, EXTRACT(EPOCH FROM next_at - clock_timestamp()))::float8 "
                "FROM quota WHERE model = %s AND day = %s FOR UPDATE",
                (tokens, model, day),
            ).fetchone()
            granted = used < per_day and (tokens_per_day is None or total < tokens_per_day)
            connection.execute(
                "UPDATE quota SET tokens = %s, requests = requests + %s, next_at = CASE WHEN %s "
                "THEN GREATEST(next_at, clock_timestamp()) + make_interval(secs => %s) "
                "ELSE next_at END WHERE model = %s AND day = %s",
                (total, int(granted), granted, spacing, model, day),
            )
            return {
                "granted": granted,
                "used": used + int(granted),
                "tokens": total,
                "wait_s": wait if granted else 0.0,
            }

    def judge_result(self, key: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT result FROM judge_results WHERE key = %s", (key,)
            ).fetchone()
            return row[0] if row else None

    def save_judge_result(self, key: str, result: dict) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO judge_results (key, result) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (key, Jsonb(result)),
            )
