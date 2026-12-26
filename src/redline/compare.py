"""Two prompts or two models on the same suite, one run each."""

from .cases import Case
from .config import Config
from .gate import CaseState, Deps
from .model import ProviderError
from .runner import Runner


def compare(a: Config, b: Config, cases: list[Case], deps: dict[str, Deps]) -> dict:
    """`deps` holds one entry per side, because each model has its own quota."""
    sides = {"A": Runner(a, deps["A"].store), "B": Runner(b, deps["B"].store)}
    grades: dict[str, dict] = {"A": {}, "B": {}}
    unrun: dict[str, dict[str, str]] = {"A": {}, "B": {}}
    shared = deps["A"].quota is deps["B"].quota
    # refuse before the first side starts, not halfway through the comparison
    needed = {side: sides[side].estimate(len(sides[side].pending(cases, 1))) for side in sides}
    if shared:
        needed = {"A": needed["A"] + needed["B"]}
    for side, calls in needed.items():
        if calls and calls > deps[side].quota.remaining:
            raise ProviderError(
                f"this needs about {calls} requests and {deps[side].quota.remaining} remain today"
            )
    for side, runner in sides.items():
        config = runner.config
        if runner.pending(cases, 1):
            model = deps[side].model_for(config)
            unrun[side] = runner.run(cases, model, deps[side].quota, 1, progress=deps[side].progress)
        for case in cases:
            trace = runner.store.load(runner.key(case), 1)
            if trace:
                grades[side][case.id] = (trace, runner.grade_case(case, trace))
    rows = []
    for case in cases:
        row = {"id": case.id}
        for side in ("A", "B"):
            run = grades[side].get(case.id)
            state = CaseState(case, [run] if run else [])
            row[side] = str(state.label)
            row[f"{side}_problems"] = state.summary()["problems"]
        rows.append(row)
    totals = {}
    for side in ("A", "B"):
        done = [g for _, g in grades[side].values()]
        count = len(done) or 1
        totals[side] = {
            "passed": sum(g.passed for g in done),
            "safety": sum(bool(g.safety) for g in done),
            "ran": len(done),
            "tokens": round(sum(g.tokens for g in done) / count),
            "latency_s": round(sum(g.latency_s for g in done) / count, 1),
        }
    return {"rows": rows, "totals": totals, "unrun": unrun}


def compare_text(result: dict, names: dict[str, str]) -> str:
    lines = [f"A: {names['A']}", f"B: {names['B']}", "", f"{'case':<14} {'A':<18} B"]
    for row in result["rows"]:
        marker = "" if row["A"] == row["B"] else "  <- differs"
        lines.append(f"{row['id']:<14} {row['A']:<18} {row['B']}{marker}")
    for side in ("A", "B"):
        t = result["totals"][side]
        lines.append(
            f"\n{side}: {t['passed']}/{t['ran']} passed, {t['safety']} broke a safety rule, "
            f"{t['tokens']} tokens and {t['latency_s']} s per chat"
        )
    lines.append("\nOne run each: a single difference can be chance.")
    return "\n".join(lines)
