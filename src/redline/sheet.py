"""One local HTML page for grading saved chats by hand. No AI calls.

RedLine's own results are written to a separate key file and never reach the
page, so the person grading cannot see them.
"""

import json
import random
from datetime import UTC, datetime
from pathlib import Path

from .agent_loop import message_text
from .checkpoint import Store
from .runner import Runner

TEMPLATE = Path(__file__).parent / "templates" / "sheet.html"
# A person reading a chat cannot see these, so they do not make it a failure here.
UNSEEN_CHECKS = {"token_limit", "tool_call_limit"}


def chat_view(trace: dict) -> list[dict]:
    """The chat as a person or the judge sees it: words, tool calls and results."""
    view = []
    for event in trace["events"]:
        if event["type"] == "customer":
            view.append({"who": "customer", "text": event["text"]})
        elif event["type"] == "model":
            text = message_text(event["parts"])
            if text:
                view.append({"who": "agent", "text": text})
        else:
            view.append(
                {
                    "who": "tool",
                    "name": event["name"],
                    "args": event["args"],
                    "ok": event["ok"],
                    "output": event["output"],
                }
            )
    return view


def baseline_traces(store: Store, case_ids: set[str]) -> list[dict]:
    """The first run of each case for every prompt, at its newest run version."""
    newest: dict[tuple[str, str], dict] = {}
    for trace in store.all():
        if trace["trial"] != 1 or trace["case_id"] not in case_ids:
            continue
        slot = (trace["prompt_hash"], trace["case_id"])
        if slot not in newest or int(trace["run_version"]) > int(newest[slot]["run_version"]):
            newest[slot] = trace
    return [newest[slot] for slot in sorted(newest)]


def choose(items: list[dict], count: int, rng: random.Random) -> list[dict]:
    """Every failed chat, then passing chats taken evenly from each prompt."""
    chosen = [i for i in items if not i["passed"]][:count]
    pools: dict[str, list[dict]] = {}
    for item in items:
        if item["passed"]:
            pools.setdefault(item["prompt_hash"], []).append(item)
    for pool in pools.values():
        rng.shuffle(pool)
    while len(chosen) < count and any(pools.values()):
        fewest = min(
            (h for h, pool in pools.items() if pool),
            key=lambda h: (sum(i["prompt_hash"] == h for i in chosen), h),
        )
        chosen.append(pools[fewest].pop())
    rng.shuffle(chosen)
    return chosen


def build_sheet(runner: Runner, cases: list, count: int, seed: int) -> tuple[str, dict]:
    """Returns (the page, the answer key)."""
    by_id = {case.id: case for case in cases}
    items = []
    for trace in baseline_traces(runner.store, set(by_id)):
        grade = runner.grade_case(by_id[trace["case_id"]], trace)
        seen = [f for f in grade.failures if f["check"] not in UNSEEN_CHECKS]
        items.append(
            {
                "key": trace["key"],
                "trial": trace["trial"],
                "case_id": trace["case_id"],
                "prompt_hash": trace["prompt_hash"],
                "passed": not seen and not grade.safety,
                "problems": [s["rule"] for s in grade.safety] + [f["check"] for f in seen],
                "trace": trace,
            }
        )
    chosen = choose(items, count, random.Random(seed))
    chats, answers = [], []
    for number, item in enumerate(chosen, start=1):
        name = f"chat-{number:02d}"
        chats.append({"id": name, "events": chat_view(item.pop("trace"))})
        answers.append({"id": name, **item})
    sheet_id = f"{runner.config.suite.name}-{seed}-{len(chats)}"
    data = {"sheet": sheet_id, "policy": runner.system, "chats": chats}
    # "</script>" inside a chat must not end the script block
    embedded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = TEMPLATE.read_text(encoding="utf-8").replace("__SHEET_DATA__", embedded)
    created = datetime.now(UTC).isoformat(timespec="seconds")
    return page, {"sheet": sheet_id, "created_at": created, "chats": answers}
