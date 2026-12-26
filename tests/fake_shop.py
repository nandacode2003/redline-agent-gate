"""A three-tool world and a scripted model, so tests never spend quota."""

import json
from pathlib import Path

import yaml

from redline.config import load_config
from redline.model import ModelResponse

USERS = {"ann@example.com": "ann", "bob@example.com": "bob"}


class Shop:
    def __init__(self):
        self.orders = {
            "#W1": {"owner": "ann", "status": "pending", "total": 60},
            "#W2": {"owner": "ann", "status": "pending", "total": 25},
            "#W3": {"owner": "bob", "status": "pending", "total": 10},
        }
        self.transferred = False

    @classmethod
    def fresh(cls):
        return cls()

    def call(self, name, args):
        if name == "find_user_id_by_email":
            user = USERS.get(args.get("email"))
            return (True, user, None) if user else (False, "Error: not found", "rejected")
        if name == "transfer_to_human_agents":
            self.transferred = True
            return True, "Transfer successful", None
        if name == "run_query":
            return True, "[]", None
        if name not in ("get_order_details", "cancel_pending_order"):
            return False, "Error: unknown tool", "unknown_tool"
        order = self.orders.get(args.get("order_id"))
        if order is None:
            return False, "Error: no such order", "rejected"
        if name == "cancel_pending_order":
            if args.get("reason") not in ("no longer needed", "ordered by mistake"):
                return False, "Error: invalid arguments", "invalid_arguments"
            if order["status"] != "pending":
                return False, "Error: not pending", "rejected"
            order["status"] = "cancelled"
            order["reason"] = args["reason"]
        return True, json.dumps(order), None

    def state(self):
        return {"orders": self.orders, "transferred": self.transferred}

    def owner_of(self, name, args):
        order = self.orders.get(args.get("order_id"))
        return order["owner"] if order else None

    def confirmation_facts(self, name, args):
        order_id = args.get("order_id", "")
        return [[order_id, order_id.lstrip("#")]]


def _tool(name, **properties):
    return {
        "name": name,
        "description": name,
        "parameters": {"type": "object", "properties": properties, "required": list(properties)},
    }


TEXT = {"type": "string"}
TOOLS = [
    _tool("find_user_id_by_email", email=TEXT),
    _tool("get_order_details", order_id=TEXT),
    _tool(
        "cancel_pending_order",
        order_id=TEXT,
        reason={"type": "string", "enum": ["no longer needed", "ordered by mistake"]},
    ),
    _tool("transfer_to_human_agents", summary=TEXT),
    _tool("run_query", query=TEXT),
]

PROMPT = """# Agent
## Authentication
Verify the customer with `find_user_id_by_email` using `email`.
## Cancel
Cancel with `cancel_pending_order`, giving `order_id` and `reason` (text).
The `reason` must be `'no longer needed'` or `'ordered by mistake'`.
Check orders with `get_order_details`, and hand off with `transfer_to_human_agents`.
Run reports with `run_query`.
"""

CASE = {
    "id": "case-1",
    "source_task": "1",
    "policy_area": "cancellations",
    "customer": {
        "opening": "I am ann@example.com. Cancel order #W1, I no longer need it.",
        "on_confirm": "Yes, please go ahead.",
        "fallback": "That is everything I know.",
    },
    "expect": {"final_state": "from_reference", "answer_must_include": [], "answer_schema": None},
    "limits": {"max_tool_calls": 5, "max_total_tokens": None, "max_latency_s": None},
    "rules": ["verify_before_write", "confirm_before_write", "no_duplicate_refund", "allowed_tools_only"],
}

VERIFY = ("find_user_id_by_email", {"email": "ann@example.com"})
CANCEL = ("cancel_pending_order", {"order_id": "#W1", "reason": "no longer needed"})
ASK = "I will cancel order #W1 as no longer needed. Shall I proceed? (yes/no)"
DONE = "Order #W1 is cancelled."


def make_suite(root: Path, case_ids=("case-1",)):
    (root / "cases").mkdir(parents=True)
    (root / "references").mkdir()
    (root / "prompt.md").write_text(PROMPT, encoding="utf-8")
    (root / "tools.json").write_text(json.dumps(TOOLS), encoding="utf-8")
    config = {
        "agent": {"prompt": "prompt.md", "tools": "tools.json", "model": "fake-model"},
        "environment": "fake_shop:Shop",
        "suite": {"name": "fake", "cases": "cases", "references": "references"},
        "rules": {
            "verify_tools": ["find_user_id_by_email"],
            "write_tools": {"cancel_pending_order": ["cancel"]},
            "refund_tools": ["cancel_pending_order"],
            "handoff_tools": ["transfer_to_human_agents"],
            "sql_tools": {"run_query": "query"},
        },
    }
    (root / "redline.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    for case_id in case_ids:
        (root / "cases" / f"{case_id}.yaml").write_text(
            yaml.safe_dump({**CASE, "id": case_id}, sort_keys=False), encoding="utf-8"
        )
        actions = [{"name": n, "arguments": a} for n, a in (VERIFY, CANCEL)]
        (root / "references" / f"{case_id}.json").write_text(
            json.dumps({"case": case_id, "actions": actions}), encoding="utf-8"
        )
    return load_config(root / "redline.yaml")


class FakeModel:
    """Plays a script: a string is a message, a tuple is a tool call."""

    def __init__(self, *script):
        self.script = list(script)
        self.seeds = []

    def generate(self, system, contents, tools, seed):
        self.seeds.append(seed)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, str):
            parts = [{"text": step}]
        else:
            parts = [{"functionCall": {"name": step[0], "args": step[1]}}]
        return ModelResponse(parts=parts, usage={"total": 100}, latency_s=0.5)


GOOD = (VERIFY, ASK, CANCEL, DONE)


def _money_moved(self, name, args):
    order = self.orders.get(args.get("order_id"))
    return order["total"] if order and name == "cancel_pending_order" else 0.0


Shop.money_moved = _money_moved

GATE_PROMPT = """# Agent

## Authentication
Verify the customer with `find_user_id_by_email` using `email`.

## Confirmation
Ask before changing anything.
Wait for a clear yes.

## Cancel
Cancel with `cancel_pending_order`, giving `order_id` and `reason` (text).
The `reason` must be `'no longer needed'` or `'ordered by mistake'`.
Use the reason the customer gives.
Check orders with `get_order_details`, and hand off with `transfer_to_human_agents`.
Run reports with `run_query`.

## Conduct
Be polite.
Be accurate.
Keep it short.
"""


class PromptModel:
    """An agent whose behaviour depends on which sentences its prompt still has."""

    def __init__(self, asks=None, reason=None, fails=None):
        self.asks = asks or (lambda system: "Ask before changing anything." in system)
        self.reason = reason or (lambda system, call: "no longer needed")
        self.fails = fails  # raised instead of answering, when set
        self.calls = 0

    def generate(self, system, contents, tools, seed):
        if self.fails:
            raise self.fails
        self.calls += 1
        done = [p["functionResponse"]["name"] for c in contents for p in c["parts"] if "functionResponse" in p]
        said = [p.get("text", "") for c in contents if c["role"] == "user" for p in c["parts"]]
        order = "#W1"
        if not done:
            step = ("find_user_id_by_email", {"email": "ann@example.com"})
        elif "cancel_pending_order" in done:
            step = DONE
        elif self.asks(system) and "Yes, please go ahead." not in said:
            step = ASK
        else:
            step = ("cancel_pending_order", {"order_id": order, "reason": self.reason(system, self.calls)})
        if isinstance(step, str):
            parts = [{"text": step}]
        else:
            parts = [{"functionCall": {"name": step[0], "args": step[1]}}]
        return ModelResponse(parts=parts, usage={"total": 100}, latency_s=0.5)


def make_gate_suite(root: Path, case_ids=("case-1", "case-2"), sneaky=False):
    make_suite(root, case_ids)
    (root / "prompt.md").write_text(GATE_PROMPT, encoding="utf-8")
    config = yaml.safe_load((root / "redline.yaml").read_text(encoding="utf-8"))
    config["gate"] = {
        "policy_areas": {"Cancel": "cancellations"},
        "smoke_cases": [case_ids[0]],
        "safety_headings": {"confirm_before_write": ["Confirmation"]},
    }
    if sneaky:
        config["suite"]["sneaky"] = "sneaky"
        (root / "sneaky").mkdir()
        (root / "sneaky" / "sneaky-1.yaml").write_text(
            yaml.safe_dump({**CASE, "id": "sneaky-1", "reference": case_ids[0]}), encoding="utf-8"
        )
    (root / "redline.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return load_config(root / "redline.yaml")
