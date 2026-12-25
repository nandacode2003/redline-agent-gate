"""Plain-text output."""

from .agent_loop import message_text


def table(results: list[dict]) -> str:
    lines = [f"{'case':<12} {'label':<17} {'calls':>5} {'tools':>5} {'tokens':>7} {'sec':>6}  problems"]
    for result in results:
        g = result["grade"]
        if g is None:
            lines.append(f"{result['case_id']:<12} {result['label']:<17}")
            continue
        problems = "; ".join(
            [f"{s['rule']}: {s['detail']}" for s in g["safety"]]
            + [f"{f['check']}: {f['detail']}" for f in g["failures"]]
        )
        if g["fallbacks"]:
            problems = f"[{g['fallbacks']} fallback] {problems}"
        lines.append(
            f"{result['case_id']:<12} {result['label']:<17} {g['model_calls']:>5} "
            f"{g['tool_calls']:>5} {g['tokens']:>7} {g['latency_s']:>6.1f}  {problems}"
        )
    graded = [r["grade"] for r in results if r["grade"]]
    if graded:
        count = len(graded)
        lines.append(
            f"\n{sum(g['passed'] for g in graded)}/{count} passed. Average per chat: "
            f"{sum(g['model_calls'] for g in graded) / count:.1f} AI calls, "
            f"{sum(g['tokens'] for g in graded) / count:.0f} tokens, "
            f"{sum(g['latency_s'] for g in graded) / count:.1f} s."
        )
    return "\n".join(lines)


def transcript(trace: dict) -> str:
    lines = [f"{trace['case_id']} trial {trace['trial']} (ended: {trace['end_reason']})"]
    for event in trace["events"]:
        if event["type"] == "customer":
            lines.append(f"\nCUSTOMER [{event['kind']}]: {event['text']}")
        elif event["type"] == "model":
            text = message_text(event["parts"])
            if text:
                lines.append(f"\nAGENT: {text}")
        else:
            output = event["output"]
            if len(output) > 300:
                output = output[:300] + "..."
            lines.append(f"  -> {event['name']}({event['args']})\n     {output}")
    return "\n".join(lines)
