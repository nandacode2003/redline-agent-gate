"""Send failed chats to LangSmith. A problem here is only noted, never fatal."""

import os
import uuid
from datetime import datetime, timedelta

import httpx

from .assertions import Grade
from .env import redact
from .sheet import chat_view

URL = "https://api.smith.langchain.com/runs"
SPACE = uuid.UUID("6f1b0b52-5a0a-4d6e-9f0e-3c1d5f3c9a10")


def run_body(trace: dict, grade: Grade, project: str) -> dict:
    # the id comes from the chat, so sending it twice does not duplicate it
    run_id = str(uuid.uuid5(SPACE, f"{trace['key']}-{trace['trial']}"))
    end = datetime.fromisoformat(trace["created_at"])
    start = end - timedelta(seconds=grade.latency_s)
    view = chat_view(trace)
    return {
        "id": run_id,
        "trace_id": run_id,
        "dotted_order": start.strftime("%Y%m%dT%H%M%S%fZ") + run_id,
        "name": trace["case_id"],
        "run_type": "chain",
        "session_name": project,
        "start_time": start.isoformat(),
        "end_time": end.isoformat(),
        "inputs": {"request": view[0]["text"] if view else ""},
        "outputs": {"chat": view},
        "error": "; ".join(
            [f"{s['rule']}: {s['detail']}" for s in grade.safety]
            + [f"{f['check']}: {f['detail']}" for f in grade.failures]
        ),
        "extra": {
            "metadata": {
                k: trace[k] for k in ("trial", "prompt_hash", "tools_hash", "model", "run_version")
            }
        },
    }


def send_failed(chats: list[tuple[dict, Grade]], client: httpx.Client | None = None) -> str:
    """Returns a note for the report, or nothing when there was nothing to say."""
    key, project = os.environ.get("LANGSMITH_API_KEY"), os.environ.get("LANGSMITH_PROJECT")
    if not chats:
        return ""
    if not key or not project:
        return "Failed chats were not sent to LangSmith: it is not configured."
    client = client or httpx.Client(timeout=30)
    sent, problem = 0, ""
    for trace, grade in chats:
        try:
            response = client.post(URL, json=run_body(trace, grade, project), headers={"x-api-key": key})
        except httpx.HTTPError as error:
            problem = type(error).__name__
            continue
        # 409: this chat was already sent
        if response.status_code < 300 or response.status_code == 409:
            sent += 1
        else:
            problem = redact(f"HTTP {response.status_code}")
    note = f"{sent} failed chat{'' if sent == 1 else 's'} sent to LangSmith"
    return f"{note}; the rest were not ({problem})." if problem else f"{note}."
