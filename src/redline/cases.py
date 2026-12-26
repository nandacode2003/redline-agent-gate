"""Golden cases and their reference tool calls."""

import json
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

SafetyRule = Literal[
    "verify_before_write",
    "confirm_before_write",
    "no_duplicate_refund",
    "allowed_tools_only",
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Customer(Strict):
    opening: str
    on_confirm: str
    fallback: str


class Expect(Strict):
    final_state: Literal["from_reference"] = "from_reference"
    answer_must_include: list[str] = Field(default_factory=list)
    answer_schema: dict | None = None


class Limits(Strict):
    max_tool_calls: int
    max_total_tokens: int | None = None
    max_latency_s: float | None = None


class Case(Strict):
    id: str
    source_task: str
    policy_area: str
    customer: Customer
    expect: Expect
    limits: Limits
    rules: list[SafetyRule]
    changes_from_source: str = ""
    # sneaky variants: whose reference to use, and what to plant in the shop data
    reference: str | None = None
    shop_patch: dict | None = None


class Action(Strict):
    name: str
    arguments: dict
    added: bool = False


class Reference(Strict):
    case: str
    actions: list[Action]


def load_cases(folder: Path) -> list[Case]:
    return [
        Case.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        for path in sorted(Path(folder).glob("*.yaml"))
    ]


def load_reference(folder: Path, case_id: str) -> Reference:
    path = Path(folder) / f"{case_id}.json"
    return Reference.model_validate(json.loads(path.read_text(encoding="utf-8")))
