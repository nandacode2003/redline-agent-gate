"""One chat between the agent and the scripted customer.

The result is a raw trace. Nothing is graded here, so grading can change and
old traces can be graded again without any AI call.
"""

import time

from .cases import Case
from .config import RulesConfig
from .customer import ScriptedCustomer
from .model import Model

MAX_MODEL_CALLS = 30
MAX_TOOL_CALLS = 30


def message_text(parts: list[dict]) -> str:
    return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()


def run_chat(
    model: Model,
    environment,
    case: Case,
    rules: RulesConfig,
    system: str,
    tools: list[dict],
    seed: int,
) -> dict:
    customer = ScriptedCustomer(case.customer)
    contents = [{"role": "user", "parts": [{"text": case.customer.opening}]}]
    events: list[dict] = [{"type": "customer", "kind": "opening", "text": case.customer.opening}]
    changes_state = set(rules.write_tools) | set(rules.handoff_tools)
    acted = False
    tool_calls = 0

    def end(reason: str) -> dict:
        return {"events": events, "end_reason": reason}

    for _ in range(MAX_MODEL_CALLS):
        response = model.generate(system, contents, tools, seed)
        events.append(
            {
                "type": "model",
                "parts": response.parts,
                "usage": response.usage,
                "latency_s": round(response.latency_s, 3),
                "finish_reason": response.finish_reason,
            }
        )
        if not response.parts:
            return end("empty_response")
        contents.append({"role": "model", "parts": response.parts})

        calls = [p["functionCall"] for p in response.parts if "functionCall" in p]
        if calls:
            results = []
            for call in calls:
                name = call.get("name", "")
                args = call.get("args") or {}
                started = time.perf_counter()
                ok, output, error = environment.call(name, args)
                events.append(
                    {
                        "type": "tool",
                        "name": name,
                        "args": args,
                        "ok": ok,
                        "error": error,
                        "output": output,
                        "latency_s": round(time.perf_counter() - started, 3),
                    }
                )
                acted = acted or (ok and name in changes_state)
                tool_calls += 1
                result = {"name": name, "response": {"result": output}}
                if "id" in call:
                    result["id"] = call["id"]
                results.append({"functionResponse": result})
            if tool_calls >= MAX_TOOL_CALLS:
                return end("tool_cap")
            contents.append({"role": "user", "parts": results})
            continue

        kind, text = customer.reply(message_text(response.parts), acted)
        if kind is None:
            return end(text)
        events.append({"type": "customer", "kind": kind, "text": text})
        contents.append({"role": "user", "parts": [{"text": text}]})

    return end("model_call_cap")
