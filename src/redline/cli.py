"""redline validate | guard | run"""

import argparse
import os
import sys
from pathlib import Path

from .api_client import post_run
from .cases import load_cases
from .checkpoint import Store
from .config import load_config
from .env import load_env, redact
from .gemini import GeminiModel
from .guard import check_prompt
from .limits import write_limits
from .model import FatalProviderError
from .quota import Quota
from .report import table, transcript
from .runner import NotEnoughQuota, Runner
from .validate import validate_suite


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


def _quota(config, env_file: Path | None) -> Quota:
    # The quota belongs to the API key, so its count lives next to .env.
    home = env_file.parent if env_file else config.root
    limits = config.limits
    return Quota(
        home / ".redline" / f"quota-{config.agent.model}.json",
        limits.requests_per_minute,
        limits.tokens_per_minute,
        limits.requests_per_day,
    )


def _resume_command(args) -> str:
    command = f"uv run redline run --config {Path(args.config).resolve().as_posix()}"
    if args.cases:
        command += f" --cases {args.cases}"
    if args.trial != 1:
        command += f" --trial {args.trial}"
    return command


def _payload(config, runner: Runner, args, results: list[dict], cases) -> dict:
    definitions = {c.id: c.model_dump() for c in cases}
    finished = [r for r in results if r["trace"]]
    return {
        "suite": config.suite.name,
        "kind": "baseline",
        "trial": args.trial,
        "version": runner.versions,
        "results": [
            {
                "case_id": r["case_id"],
                "baseline_key": r["key"],
                "case_input_hash": r["trace"]["case_input_hash"],
                "definition": definitions[r["case_id"]],
                "label": r["label"],
                "grade": r["grade"],
                "trace": r["trace"],
            }
            for r in finished
        ],
    }


def _run(config, args, env_file) -> int:
    cases = load_cases(config.path(config.suite.cases))
    if args.cases:
        wanted = args.cases.split(",")
        unknown = set(wanted) - {c.id for c in cases}
        if unknown:
            print(f"unknown cases: {', '.join(sorted(unknown))}")
            return 2
        cases = [c for c in cases if c.id in wanted]
    runner = Runner(config, Store(config.root / ".redline"))
    quota = _quota(config, env_file)

    if args.carry_over:
        carried, differing = runner.carry_over(cases, args.carry_over, args.trial)
        print(f"Carried over, verified by replay: {len(carried)}")
        print(f"Differ and must be rerun: {', '.join(differing) or 'none'}")
        return 0

    unrun: dict[str, str] = {}
    if not args.saved_only and runner.pending(cases, args.trial):
        model = GeminiModel(config.agent.model, config.agent.thinking_level, quota)
        try:
            unrun = runner.run(cases, model, quota, args.trial, progress=lambda m: print(m, flush=True))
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
        url = args.api_url or os.environ.get("REDLINE_API_URL", "")
        if not url:
            print("Not posted: set REDLINE_API_URL or pass --api-url.")
            return 2
        answer = post_run(url, _payload(config, runner, args, results, cases))
        print(f"Posted to the API: {answer}")

    if unrun:
        print(f"{len(unrun)} case(s) not run. Resume with:\n  {_resume_command(args)}")
        return 3
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="redline", description="A release gate for AI agents.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("validate", "check the cases by replaying their reference tool calls"),
        ("guard", "check the prompt against the tool definitions"),
        ("run", "run the cases once and grade them"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--config", default="redline.yaml")
        if name == "run":
            sub.add_argument("--cases", help="comma-separated case ids (default: all)")
            sub.add_argument("--trial", type=int, default=1, help="trial number, also the seed")
            sub.add_argument(
                "--carry-over",
                metavar="RUN_VERSION",
                help="replay runs saved under an older version and keep the identical ones",
            )
            sub.add_argument("--saved-only", action="store_true", help="grade saved traces, no AI calls")
            sub.add_argument("--show", help="print the chat of one case")
            sub.add_argument("--set-limits", action="store_true", help="set token and latency limits")
            sub.add_argument("--post", action="store_true", help="send the results to the API")
            sub.add_argument("--api-url", help="API address (default: REDLINE_API_URL)")
    args = parser.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    config = load_config(args.config)
    env_file = load_env(config.root)
    try:
        if args.command == "validate":
            code = _validate(config, args)
        elif args.command == "guard":
            code = _guard(config, args)
        else:
            code = _run(config, args, env_file)
    except (FatalProviderError, RuntimeError) as error:
        print(redact(str(error)))
        code = 2
    sys.exit(code)
