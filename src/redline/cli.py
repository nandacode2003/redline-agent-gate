"""redline validate | guard | run | gate | compare | sheet | judge"""

import argparse
import json
import math
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .api_client import ApiClient
from .cases import load_cases
from .checkpoint import Store, SyncedStore
from .comment import post_comment, render
from .compare import compare, compare_text
from .config import load_config
from .env import load_env, redact
from .gate import GREEN, INCOMPLETE, RED, Deps, Gate, check
from .gemini import GeminiModel
from .groq import GroqModel
from .guard import check_prompt
from .judge import Judge, card_text, report_card, run_checks
from .langsmith import send_failed
from .limits import write_limits
from .model import FatalProviderError, ProviderError
from .quota import Quota, SharedQuota
from .report import table, transcript
from .runner import NotEnoughQuota, Runner
from .selftest import self_test
from .sheet import build_sheet
from .validate import validate_suite
from .versions import BadPullRequest, load_pr_agent


def _say(message: str) -> None:
    print(message, flush=True)


# shared state


def _store(config, api: ApiClient | None) -> Store:
    folder = config.root / ".redline"
    return SyncedStore(folder, api) if api else Store(folder)


def _quota(config, env_file: Path | None, api: ApiClient | None) -> Quota:
    # The quota belongs to the API key, so its count lives next to .env.
    home = env_file.parent if env_file else config.root
    limits = config.limits
    model = f"{config.agent.model}@{limits.account}" if limits.account else config.agent.model
    settings = (
        home / ".redline" / f"quota-{model}.json",
        limits.requests_per_minute,
        limits.tokens_per_minute,
        limits.requests_per_day,
    )
    return SharedQuota(api, model, *settings) if api else Quota(*settings)


def _judge(config, env_file: Path | None, api: ApiClient | None) -> Judge:
    home = env_file.parent if env_file else config.root
    settings = config.judge
    name = "groq-" + settings.model.replace("/", "-")
    limits = {
        "requests_per_minute": settings.requests_per_minute,
        "tokens_per_minute": settings.tokens_per_minute,
        "requests_per_day": math.floor(settings.requests_per_day * settings.daily_share),
        "tokens_per_day": math.floor(settings.tokens_per_day * settings.daily_share),
        "zone": ZoneInfo("UTC"),
    }
    path = home / ".redline" / f"quota-{name}.json"
    quota = SharedQuota(api, name, path, **limits) if api else Quota(path, **limits)
    model = GroqModel(settings.model, quota, settings.daily_share)
    return Judge(model, config.root / ".redline" / "judge", api)


class BlameLedger:
    """Blame calls already spent on a pull request, kept with the shared counts."""

    def __init__(self, api: ApiClient, suite: str, number: int) -> None:
        self.api = api
        self.slot = {"model": f"blame-{suite}-pr-{number}", "day": "1970-01-01"}

    def used(self) -> int:
        return self.api.get("/v1/quota", self.slot)["used"]

    def add(self, calls: int) -> None:
        total = self.used() + calls  # one gate runs at a time
        self.api.post("/v1/quota/report", {**self.slot, "at_least": total, "tokens": 0})


def _gemini(quota: Quota):
    return lambda config: GeminiModel(config.agent.model, config.agent.thinking_level, quota)


# commands


def _validate(config, args) -> int:
    errors, mix = validate_suite(config)
    for case_id, problems in errors.items():
        for problem in problems:
            print(f"{case_id}: {problem}")
    total = sum(mix.values())
    rejected = len([c for c in errors if c != "suite"])
    print(f"{total - rejected}/{total} cases accepted")
    print(", ".join(f"{area}: {count}" for area, count in sorted(mix.items())))
    return 1 if errors else 0


def _guard(config, args) -> int:
    errors = check_prompt(config.prompt_text(), config.tool_definitions())
    for error in errors:
        print(error)
    print("drift guard: " + ("FAILED" if errors else "passed"))
    return 1 if errors else 0


def _resume_command(args) -> str:
    command = f"uv run redline run --config {Path(args.config).resolve().as_posix()}"
    if args.prompt:
        command += f" --prompt {Path(args.prompt).resolve().as_posix()}"
    if args.sneaky:
        command += " --sneaky"
    if args.cases:
        command += f" --cases {args.cases}"
    if args.trial != 1:
        command += f" --trial {args.trial}"
    if args.fit:
        command += " --fit"
    return command


def _results_payload(results: list[dict], cases) -> list[dict]:
    definitions = {c.id: c.model_dump() for c in cases}
    return [
        {
            "case_id": r["case_id"],
            "baseline_key": r["key"],
            "case_input_hash": r["trace"]["case_input_hash"],
            "definition": definitions[r["case_id"]],
            "label": r["label"],
            "grade": r["grade"],
            "trace": r["trace"],
        }
        for r in results
        if r["trace"]
    ]


def _run(config, args, env_file) -> int:
    if args.prompt:
        config = config.variant(prompt=Path(args.prompt).read_text(encoding="utf-8"))
    cases = load_cases(config.path(config.suite.sneaky if args.sneaky else config.suite.cases))
    if args.cases:
        wanted = args.cases.split(",")
        unknown = set(wanted) - {c.id for c in cases}
        if unknown:
            print(f"unknown cases: {', '.join(sorted(unknown))}")
            return 2
        cases = [c for c in cases if c.id in wanted]
    api = None if args.saved_only and not args.post else ApiClient.from_env(args.api_url or "")
    if api:
        api.wake()
    runner = Runner(config, _store(config, api))

    if args.carry_over:
        carried, differing = runner.carry_over(cases, args.carry_over, args.trial)
        print(f"Carried over, verified by replay: {len(carried)}")
        print(f"Differ and must be rerun: {', '.join(differing) or 'none'}")
        return 0

    quota = _quota(config, env_file, api)
    quota.cap = args.limit
    unrun: dict[str, str] = {}
    if not args.saved_only:
        todo = runner.pending(cases, args.trial)
        if args.fit:
            # as many whole chats as today's quota can finish
            while todo and runner.estimate(len(todo)) > quota.remaining:
                unrun[todo.pop().id] = "does not fit today"
        if todo:
            model = GeminiModel(config.agent.model, config.agent.thinking_level, quota)
            try:
                unrun |= runner.run(todo, model, quota, args.trial, progress=_say)
            except NotEnoughQuota as error:
                print(f"Not starting: {error}\nResume with:\n  {_resume_command(args)}")
                return 3

    results = runner.results(cases, args.trial)
    print(table(results))
    print(f"Requests used today: {quota.used} of {quota.rpd}")

    if args.show:
        for result in results:
            if result["case_id"] == args.show and result["trace"]:
                print("\n" + transcript(result["trace"]))

    if args.set_limits:
        folder = config.path(config.suite.cases)
        for result in results:
            if result["grade"]:
                write_limits(
                    folder / f"{result['case_id']}.yaml",
                    result["grade"]["tokens"],
                    result["grade"]["latency_s"],
                )
        print("Limits written to the case files.")

    if args.post:
        if not api:
            print("Not posted: set REDLINE_API_URL or pass --api-url.")
            return 2
        payload = {
            "suite": config.suite.name,
            "kind": "baseline",
            "trial": args.trial,
            "version": runner.versions,
            "results": _results_payload(results, cases),
        }
        print(f"Posted to the API: {api.post('/v1/runs', payload)}")

    if unrun:
        print(f"{len(unrun)} case(s) not run. Resume with:\n  {_resume_command(args)}")
        return 3
    return 0


def _selftest(config, args, env_file) -> int:
    by_id = {c.id: c for c in load_cases(config.path(config.suite.cases))}
    wanted = args.cases.split(",")
    unknown = set(wanted) - set(by_id)
    if unknown:
        print(f"unknown cases: {', '.join(sorted(unknown))}")
        return 2
    api = ApiClient.from_env()
    if api:
        api.wake()
    quota = _quota(config, env_file, api)
    quota.cap = args.limit
    deps = Deps(_store(config, api), quota, _gemini(quota), None, _say)
    cases = [by_id[i] for i in wanted]
    gate, report = self_test(config, cases, deps, args.name)
    report["quota"] = {"run": quota.spent, "today": quota.used, "limit": quota.rpd, "refused": quota.refused}
    print(render(report))
    if api:
        results = [
            {
                "case_id": s.case.id,
                "key": gate.new.key(s.case),
                "label": str(s.label),
                "grade": s.new[0][1].as_dict(),
                "trace": s.new[0][0],
            }
            for s in gate.states
            if s.new
        ]
        payload = {
            "suite": f"{config.suite.name}-self-test",
            "kind": "pr",
            "trial": 1,
            "version": gate.new.versions,
            "results": _results_payload(results, cases),
            "report": {**report, "finished_at": datetime.now(UTC).isoformat(timespec="seconds")},
        }
        print(f"Posted to the API: {api.post('/v1/runs', payload)}")
    return {GREEN: 0, RED: 1, INCOMPLETE: 3}[report["status"]]


def _gate_report(base, pr_root: Path, args, env_file) -> dict:
    try:
        pr = load_pr_agent(base, pr_root)
    except BadPullRequest as error:
        return {"status": RED, "headline": str(error), "cases": [], "receipt": None, "blame": None}
    report, untested = check(base, pr, pr_root, args.fork)
    if report:
        return report

    api = ApiClient.from_env()
    if api is None and os.environ.get("GITHUB_ACTIONS"):
        raise ProviderError("REDLINE_API_URL is not set")
    if api:
        _say("waking the API")
        api.wake()
    quota = _quota(pr, env_file, api)
    try:
        judge = _judge(base, env_file, api)
    except (FatalProviderError, ProviderError, RuntimeError) as error:
        _say(f"no judge: {redact(str(error))}")
        judge = None
    ledger = BlameLedger(api, base.suite.name, args.number) if api and args.number else None
    gate = Gate(base, pr, Deps(_store(base, api), quota, _gemini(quota), judge, _say, ledger))
    report = {**gate.run(), "untested": untested}
    report["notes"].append(send_failed(gate.failed_chats()))
    report["notes"] = [note for note in report["notes"] if note]
    if judge:
        # tokens of the last answer have not been counted by the API yet
        try:
            getattr(judge.model.quota, "flush", lambda: None)()
        except (ProviderError, RuntimeError) as error:
            _say(f"the judge's token count was not saved: {error}")
    report["quota"] = {"run": quota.spent, "today": quota.used, "limit": quota.rpd, "refused": quota.refused}
    if api:
        results = [
            {
                "case_id": s.case.id,
                "key": gate.new.key(s.case),
                "label": str(s.label),
                "grade": s.new[0][1].as_dict(),
                "trace": s.new[0][0],
            }
            for s in gate.states
            if s.new
        ]
        payload = {
            "suite": base.suite.name,
            "kind": "pr",
            "trial": 1,
            "version": gate.new.versions,
            "results": _results_payload(results, [s.case for s in gate.states]),
            "report": {
                **report,
                "pull_request": args.number,
                "commit": args.commit,
                "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            "blame": report["blame"],
        }
        try:
            _say(f"posted to the API: {api.post('/v1/runs', payload)}")
        except (ProviderError, RuntimeError) as error:
            # the verdict stands, but the history would miss it
            report["notes"].append(f"The results were not saved to the API: {error}")
    return report


def _gate(args) -> int:
    base = load_config(Path(args.base) / "redline.yaml")
    env_file = None if args.fork else load_env(base.root)
    try:
        report = _gate_report(base, Path(args.pr), args, env_file)
    except (ProviderError, FatalProviderError, RuntimeError) as error:
        headline = "RedLine could not finish: " + redact(str(error))
        report = {"status": INCOMPLETE, "headline": headline, "cases": [], "receipt": None}
    body = render(report)
    print(body)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(body + "\n")
    token, repository = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if args.number and token and repository and not args.fork:
        try:
            _say(f"PR comment {post_comment(token, repository, args.number, body)}")
        except Exception as error:  # the verdict must not depend on the comment
            _say(f"the PR comment failed: {type(error).__name__}")
    return {GREEN: 0, RED: 1, INCOMPLETE: 3}[report["status"]]


def _compare(config, args, env_file) -> int:
    if bool(args.prompt_b) == bool(args.model_b):
        print("Pass either --prompt-b or --model-b.")
        return 2
    if args.prompt_b:
        other = config.variant(prompt=Path(args.prompt_b).read_text(encoding="utf-8"))
        names = {"A": config.agent.prompt, "B": args.prompt_b}
    else:
        agent = config.agent.model_validate({**config.agent.model_dump(), "model": args.model_b})
        other = config.variant(agent=agent)
        names = {"A": config.agent.model, "B": args.model_b}
    cases = load_cases(config.path(config.suite.cases))
    if args.cases:
        cases = [c for c in cases if c.id in args.cases.split(",")]
    api = ApiClient.from_env()
    if api:
        api.wake()
    store = _store(config, api)
    quota_a = _quota(config, env_file, api)
    quota_b = quota_a if other.agent.model == config.agent.model else _quota(other, env_file, api)
    deps = {
        "A": Deps(store, quota_a, _gemini(quota_a), progress=_say),
        "B": Deps(store, quota_b, _gemini(quota_b), progress=_say),
    }
    result = compare(config, other, cases, deps)
    print(compare_text(result, names))
    return 3 if any(result["unrun"].values()) else 0


def _sheet(config, args) -> int:
    out = Path(args.out)
    if out.exists() and not args.force:
        print(f"{out} already exists. Pass --force to replace it.")
        return 2
    cases = load_cases(config.path(config.suite.cases))
    runner = Runner(config, _store(config, None))
    page, key = build_sheet(runner, cases, args.count, args.seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    key_path = config.root / ".redline" / "sheet-key.json"
    key_path.write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{len(key['chats'])} chats written to {out.resolve()}")
    print(f"RedLine's own results are only in {key_path}")
    return 0


def _judge_command(config, args, env_file) -> int:
    folder = config.root / ".redline"
    key = json.loads((folder / "sheet-key.json").read_text(encoding="utf-8"))
    results_path = folder / "judge-results.json"
    if args.action == "report":
        if not args.grades:
            print("Pass --grades with the JSON you exported from the grading sheet.")
            return 2
        export = json.loads(Path(args.grades).read_text(encoding="utf-8"))
        if export.get("sheet") != key["sheet"]:
            print("Those grades belong to another sheet.")
            return 2
        if not export.get("complete"):
            print("The sheet is not finished. Grade every chat first, so the marks stay independent.")
            return 2
        card = report_card(json.loads(results_path.read_text(encoding="utf-8")), export["grades"])
        (folder / "judge-card.json").write_text(json.dumps(card, indent=1), encoding="utf-8")
        print(card_text(card))
        return 0

    api = ApiClient.from_env()
    if api:
        api.wake()
    store = Store(folder)
    traces = {i["id"]: store.load(i["key"], i["trial"]) for i in key["chats"]}
    judge = _judge(config, env_file, api)
    results = run_checks(judge, traces, key["chats"], config.prompt_text(), progress=_say)
    quota = judge.model.quota
    getattr(quota, "flush", lambda: None)()
    results_path.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(f"{results['done']} of {results['total']} judge answers saved. The marks are not shown here.")
    print(f"Judge requests used today: {quota.used} of {quota.rpd} allowed.")
    if results["stopped"]:
        print(f"Stopped: {results['stopped']}. Run the same command again tomorrow.")
        return 3
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="redline", description="A release gate for AI agents.")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, help_text: str):
        sub = commands.add_parser(name, help=help_text)
        if name != "gate":
            sub.add_argument("--config", default="redline.yaml")
        return sub

    command("validate", "check the cases by replaying their reference tool calls")
    command("guard", "check the prompt against the tool definitions")

    run = command("run", "run the cases once and grade them")
    run.add_argument("--cases", help="comma-separated case ids (default: all)")
    run.add_argument("--sneaky", action="store_true", help="run the sneaky customers instead")
    run.add_argument("--prompt", help="try this prompt file instead of the configured one")
    run.add_argument("--trial", type=int, default=1, help="trial number, also the seed")
    run.add_argument("--limit", type=int, help="most requests this command may make")
    run.add_argument("--fit", action="store_true", help="run as many cases as today's quota allows")
    run.add_argument(
        "--carry-over",
        metavar="RUN_VERSION",
        help="replay runs saved under an older version and keep the identical ones",
    )
    run.add_argument("--saved-only", action="store_true", help="grade saved traces, no AI calls")
    run.add_argument("--show", help="print the chat of one case")
    run.add_argument("--set-limits", action="store_true", help="set token and latency limits")
    run.add_argument("--post", action="store_true", help="send the results to the API")
    run.add_argument("--api-url", help="API address (default: REDLINE_API_URL)")

    selftest = command("selftest", "run the configured agent against itself, with fresh chats")
    selftest.add_argument("--name", required=True, help="keeps this test's chats apart")
    selftest.add_argument("--cases", required=True, help="comma-separated case ids, run in this order")
    selftest.add_argument("--limit", type=int, required=True, help="most requests it may make")

    gate = command("gate", "check a pull request against the base branch")
    gate.add_argument("--base", required=True, help="checkout of the base branch")
    gate.add_argument("--pr", required=True, help="checkout of the pull request, read as data")
    gate.add_argument("--fork", action="store_true", help="drift guard only, no secrets")
    gate.add_argument("--number", type=int, help="pull request number, for the comment")
    gate.add_argument("--commit", default="", help="commit being checked")

    both = command("compare", "run two prompts or two models on the same suite")
    both.add_argument("--prompt-b", help="prompt file to compare with the configured one")
    both.add_argument("--model-b", help="model to compare with the configured one")
    both.add_argument("--cases", help="comma-separated case ids (default: all)")

    sheet = command("sheet", "make a page for grading saved chats by hand")
    sheet.add_argument("--out", required=True, help="the HTML file to write")
    sheet.add_argument("--count", type=int, default=40)
    sheet.add_argument("--seed", type=int, default=1, help="fixes the order of the chats")
    sheet.add_argument("--force", action="store_true", help="replace an existing file")

    judge = command("judge", "grade the sheet's chats with the judge, or compare it with yours")
    judge.add_argument("action", choices=["run", "report"])
    judge.add_argument("--grades", help="the JSON exported from the grading sheet")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if args.command == "gate":
        sys.exit(_gate(args))
    config = load_config(args.config)
    env_file = load_env(config.root)
    try:
        if args.command == "validate":
            code = _validate(config, args)
        elif args.command == "guard":
            code = _guard(config, args)
        elif args.command == "sheet":
            code = _sheet(config, args)
        elif args.command == "selftest":
            code = _selftest(config, args, env_file)
        elif args.command == "compare":
            code = _compare(config, args, env_file)
        elif args.command == "judge":
            code = _judge_command(config, args, env_file)
        else:
            code = _run(config, args, env_file)
    except (FatalProviderError, ProviderError, RuntimeError) as error:
        print(redact(str(error)))
        code = 2
    sys.exit(code)
