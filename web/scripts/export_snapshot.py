"""Export the saved runs to web/data/snapshot.json, the only data the site reads.

    uv run python web/scripts/export_snapshot.py

Reads the database in a read-only session and makes no AI call. The database keeps
chats, not regrades, so each saved chat is graded here with the engine's own grading
code, the way the pull request gate does it. Run it again after new runs are saved.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import psycopg

from redline.agent_loop import message_text
from redline.assertions import Grade
from redline.cases import load_cases
from redline.checkpoint import Store
from redline.config import load_config
from redline.env import SECRET_NAMES, load_env
from redline.hashing import baseline_key, digest, prompt_hash
from redline.labels import BLOCKING, MAX_RUNS, Label, Outcome, label, next_run
from redline.runner import Runner

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "web" / "data" / "snapshot.json"
SUITE = "demo-shop-retail"
PULL_REQUEST = 2

# The prompts the site talks about, by content hash.
ORIGINAL = "00f6b6805d3e8dd84287ffbd6486731261b3506378aa7cb95ce228965515c952"
FIRST_PUSH = "a0b32485d610b47c77e2b85d5438985c7c2c0ea849c021f3ca9e0aebe586ef8c"
SECOND_PUSH = "91414fd7c1c1aba653bb6df228fc1aa6bad26160d3ae835f26125a8dc6176e99"
UNSAFE_BRANCH = "no-confirmation-step"  # Test A: whatever prompt this branch holds
FIRST_SELF_TEST = "self-test"
FINAL_SELF_TEST = "test-b"  # Test B

NOW = "3"  # after the scripted-customer fix
BEFORE_FIX = "2"

_runner: Runner
_cases: dict


def start(shop: str) -> None:
    global _runner, _cases
    config = load_config(Path(shop) / "redline.yaml")
    _runner = Runner(config, Store(Path(shop) / ".redline"))
    _cases = {c.id: c for c in load_cases(config.path(config.suite.cases))}


def grade(trace: dict) -> dict:
    return _runner.grade_case(_cases[trace["case_id"]], trace).as_dict()


def key(prompt: str, case, run_version: str, test: str | None = None) -> str:
    plain = baseline_key({**_runner.versions, "prompt_hash": prompt, "run_version": run_version}, case)
    return digest(f"{test}:{plain}") if test else plain


def short(case_id: str) -> str:
    return case_id.removeprefix("retail-")


def status_of(new: list[Grade], old: list[Grade]) -> str:
    a, b = [Outcome.of(g) for g in new], [Outcome.of(g) for g in old]
    if not a:
        return "none"
    result = label(a, b)
    if result in BLOCKING:
        return "block"
    if result == Label.KNOWN_ISSUE:
        return "known"
    if result == Label.NEEDS_REVIEW:
        return "short" if next_run(a, b) else "review"
    return "pass"


def broke(grades: list[Grade]) -> dict[str, int]:
    """How many runs broke each rule or check."""
    return dict(sorted(Counter(p for g in grades for p in Outcome.of(g).broken | Outcome.of(g).failed).items()))


class Saved:
    def __init__(self, traces: list[dict], grades: dict[tuple[str, int], dict]) -> None:
        self.chats = defaultdict(list)
        for trace in sorted(traces, key=lambda t: t["trial"]):
            if trace["trial"] <= MAX_RUNS:
                grade_ = grades.get((trace["key"], trace["trial"]))
                if grade_:
                    self.chats[trace["key"]].append((trace, Grade(**grade_)))

    def get(self, prompt: str, case, run_version: str = NOW, test: str | None = None):
        return self.chats.get(key(prompt, case, run_version, test), [])

    def run(self, run_id: str, prompt: str, test: str | None = None, only: set | None = None) -> dict:
        cases = {}
        for case in _cases.values():
            new = [g for _, g in self.get(prompt, case, test=test)] if only is None or case.id in only else []
            old = [g for _, g in self.get(ORIGINAL, case)]
            cases[short(case.id)] = {
                "status": status_of(new, old),
                "runs": len(new),
                "passed": sum(g.passed for g in new),
                "broke": broke(new),
            }
        blocked = any(c["status"] == "block" for c in cases.values())
        return {"id": run_id, "verdict": "block" if blocked else "pass", "cases": cases}

    def first(self, run_id: str, prompt: str, test: str | None = None) -> dict:
        """The first run of every case, as it was before the scripted-customer fix."""
        runs = [self.get(prompt, case, BEFORE_FIX, test) for case in _cases.values()]
        grades = [r[0][1] for r in runs if r]
        return {
            "id": run_id,
            "of": len(grades),
            "passed": sum(g.passed for g in grades),
            "tokens": round(sum(g.tokens for g in grades) / len(grades)),
            "over": sum(any(f["check"] == "token_limit" for f in g.failures) for g in grades),
        }


def shown(trace: dict, grade_: Grade) -> list[dict]:
    """The whole conversation, with each broken rule placed on the call that broke it."""
    marks = {}
    if grade_.safety:
        seen = 0
        for i, event in enumerate(trace["events"]):
            if event["type"] == "tool" and event["name"] in _runner.config.rules.write_tools:
                found = grade({**trace, "events": trace["events"][: i + 1]})["safety"]
                if len(found) > seen:
                    marks[i], seen = found[seen], len(found)
    messages, last_args = [], {}
    for i, event in enumerate(trace["events"]):
        if event["type"] == "customer":
            messages.append({"who": "customer", "text": event["text"]})
        elif event["type"] == "model":
            if text := message_text(event["parts"]):
                messages.append({"who": "agent", "text": text})
        else:
            message = {k: event[k] for k in ("name", "args", "ok", "output")}
            if i in marks:
                message["broke"] = marks[i]["rule"]
                before = last_args.get(event["name"])
                if before and "changed after the yes" in marks[i]["detail"]:
                    message["changed"] = [k for k in event["args"] if event["args"][k] != before.get(k)]
            last_args[event["name"]] = event["args"]
            messages.append({"who": "tool", **message})
    return messages


def side(runs: list[tuple[dict, Grade]], pick) -> dict:
    index = next((i for i, (_, g) in enumerate(runs) if pick(g)), 0)
    trace, chosen = runs[index]
    limits = _cases[trace["case_id"]].limits
    grades = [g for _, g in runs]
    return {
        "run": index + 1,
        "runs": len(runs),
        "passed": sum(g.passed for g in grades),
        "broke": broke(grades),
        "tokens": round(sum(g.tokens for g in grades) / len(grades)),
        "failed": sorted({f["check"] for f in chosen.failures}),
        "chat_tokens": chosen.tokens,
        "chat_calls": chosen.tool_calls,
        "token_limit": limits.max_total_tokens,
        "call_limit": limits.max_tool_calls,
        "messages": shown(trace, chosen),
    }


def chats(saved: Saved) -> dict:
    found = {}
    for case in _cases.values():
        old, new = saved.get(ORIGINAL, case), saved.get(SECOND_PUSH, case)
        if not old or not new:
            continue
        # the clearest example: a broken safety rule, then any failure, then the first run
        worst = (lambda g: bool(g.safety)) if any(g.safety for _, g in new) else (lambda g: not g.passed)
        found[short(case.id)] = {"old": side(old, lambda g: g.passed), "new": side(new, worst)}
    return found


def unsafe_prompts(shop: Path) -> set[str]:
    """The prompt on the test branch, here and on GitHub as last fetched."""
    found = set()
    for ref in (UNSAFE_BRANCH, f"origin/{UNSAFE_BRANCH}"):
        shown_ = subprocess.run(
            ["git", "-C", str(shop), "show", f"{ref}:system_prompt.md"], capture_output=True
        )
        if shown_.returncode == 0:
            found.add(prompt_hash(shown_.stdout.decode("utf-8")))
    return found


def final_tests(saved: Saved, rows: list[dict], unsafe: set[str]) -> dict:
    """Filled in as soon as the database holds them. The newest saved run counts."""
    tests = {}
    for row in rows:
        report = row["report"]
        if row["suite"] == SUITE and row["prompt"] in unsafe and report.get("pull_request"):
            name, prompt, test = "unsafe", row["prompt"], None
        elif report.get("self_test") == FINAL_SELF_TEST:
            name, prompt, test = "again", ORIGINAL, FINAL_SELF_TEST
        else:
            if report.get("pull_request") not in (None, PULL_REQUEST):
                print(
                    f"pull request #{report['pull_request']} has a saved run, but not with the prompt on "
                    f"{UNSAFE_BRANCH}. If it is the final test, run git fetch in the demo shop first."
                )
            continue
        stored = {c["id"]: c["label"] for c in report["cases"]}
        run = saved.run(name, prompt, test, set(stored))
        status = report["status"]
        run["verdict"] = {"red": "block", "green": "pass"}.get(status, "part")
        for case_id, stored_label in stored.items():
            here = run["cases"].get(short(case_id))
            if here and (here["status"] == "block") != (stored_label in BLOCKING):
                sys.exit(f"{name}: {case_id} grades as {here['status']} but was saved as {stored_label}")
        tests[name] = run
    return tests


def edits(blames: list[dict]) -> list[dict]:
    """The first push's edits, and what the Blame Finder saved about the kept one."""
    found = {}
    for row in blames:
        if row["prompt"] == FIRST_PUSH:
            for item in row["result"]["found"]:
                for e in item["edits"]:
                    found[e["number"]] = {"n": e["number"], "area": e["heading"], "old": e["old"], "new": e["new"]}
    for row in blames:
        if row["prompt"] != SECOND_PUSH:
            continue
        for item in row["result"]["found"]:
            if item["confirmed"]:
                proof = {
                    "case": short(item["case_id"]),
                    "check": item["problem"],
                    "with": item["guilty_failed"],
                    "without": [item["undone_passed"][1] - item["undone_passed"][0], item["undone_passed"][1]],
                }
                for e in item["edits"]:
                    for known in found.values():
                        if (known["old"], known["new"]) == (e["old"], e["new"]):
                            known["proof"] = proof
    return [found[n] for n in sorted(found)]


def judge(shop: Path) -> dict | None:
    """Totals only. The person's marks are never in the database, so the summary
    comes from `redline judge report`; without that file the last export is kept."""
    card = shop / ".redline" / "judge-card.json"
    if card.is_file():
        return json.loads(card.read_text(encoding="utf-8"))
    print("no judge-card.json here, so the judge totals of the last export are kept")
    return json.loads(OUT.read_text(encoding="utf-8"))["judge"] if OUT.is_file() else None


def read_database() -> dict:
    url = os.environ.get("DATABASE_URL_DIRECT") or os.environ["DATABASE_URL"]
    with psycopg.connect(url, connect_timeout=20) as connection:
        connection.read_only = True
        runs = connection.execute(
            "SELECT s.name, v.prompt_hash, r.report FROM runs r JOIN versions v ON v.id = r.version_id "
            "JOIN suites s ON s.id = v.suite_id WHERE r.report IS NOT NULL ORDER BY r.id"
        )
        blames = connection.execute(
            "SELECT v.prompt_hash, b.result FROM blame_results b JOIN runs r ON r.id = b.run_id "
            "JOIN versions v ON v.id = r.version_id ORDER BY b.id"
        )
        newest = connection.execute("SELECT max(created_at) FROM chats").fetchone()[0]
        return {
            "runs": [dict(zip(("suite", "prompt", "report"), row)) for row in runs],
            "blames": [dict(zip(("prompt", "result"), row)) for row in blames],
            "traces": [row[0] for row in connection.execute("SELECT trace FROM chats")],
            "data_until": newest.isoformat(timespec="seconds"),
        }


def grade_all(traces: list[dict], shop: Path, unsafe: set[str]) -> dict[tuple[str, int], dict]:
    prompts = {ORIGINAL, FIRST_PUSH, SECOND_PUSH} | unsafe
    wanted = [
        t
        for t in traces
        if t["case_id"] in _cases
        and t["prompt_hash"] in prompts
        and t["run_version"] in (BEFORE_FIX, NOW)
        and t["trial"] <= MAX_RUNS
    ]
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1), initializer=start, initargs=(str(shop),)) as pool:
        return {
            (t["key"], t["trial"]): g for t, g in zip(wanted, pool.map(grade, wanted, chunksize=4))
        }


def build(data: dict, shop: Path) -> dict:
    unsafe = unsafe_prompts(shop)
    saved = Saved(data["traces"], grade_all(data["traces"], shop, unsafe))
    pushes = [r for r in data["runs"] if r["report"].get("pull_request") == PULL_REQUEST]
    alarms = next(
        sum(c["label"] in BLOCKING for c in r["report"]["cases"])
        for r in data["runs"]
        if r["report"].get("self_test") is True  # saved before tests had names
    )
    return {
        "data_until": data["data_until"],
        # a chat copied to a new run version is still one chat
        "chats_saved": sum(not t.get("provenance") for t in data["traces"]),
        "cases": [{"id": short(c.id), "area": c.policy_area} for c in _cases.values()],
        "runs": [
            saved.run("self", ORIGINAL, FIRST_SELF_TEST),
            saved.run("red", FIRST_PUSH),
            saved.run("now", SECOND_PUSH),
        ],
        "tests": final_tests(saved, data["runs"], unsafe),
        "first": [
            saved.first("original", ORIGINAL),
            saved.first("again", ORIGINAL, FIRST_SELF_TEST),
            saved.first("red", FIRST_PUSH),
            saved.first("now", SECOND_PUSH),
        ],
        "self_test_alarms": alarms,
        "calls_for_second_push": sum(
            r["report"]["quota"]["run"] for r in pushes if r["prompt"] == SECOND_PUSH
        ),
        "edits": edits(data["blames"]),
        "chats": chats(saved),
        "judge": judge(shop),
    }


def refuse_private(text: str) -> None:
    """Stop before writing if a secret or a real email address got in."""
    for name in SECRET_NAMES:
        value = os.environ.get(name, "")
        if len(value) >= 8 and value in text:
            sys.exit(f"{name} is in the export, so nothing was written")
    real = {m for m in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text) if not m.endswith("@example.com")}
    if real:
        sys.exit("the export holds an email address outside example.com, so nothing was written")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shop", type=Path, default=REPO.parent / "redline-demo-shop")
    shop = parser.parse_args().shop.resolve()
    load_env(REPO)
    start(str(shop))
    snapshot = build(read_database(), shop)
    text = json.dumps(snapshot, indent=1, ensure_ascii=False) + "\n"
    refuse_private(text)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    tests = ", ".join(f"{k}: {v['verdict']}" for k, v in snapshot["tests"].items()) or "not run yet"
    print(f"{OUT}: {len(text) // 1024} KB, {snapshot['chats_saved']} chats. Final tests: {tests}.")


if __name__ == "__main__":
    main()
