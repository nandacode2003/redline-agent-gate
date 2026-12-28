"""Content keys for saved runs. A commit id is never part of a key."""

import hashlib
import json

from .cases import Case
from .config import Config

# Bump only when the agent loop, scripted customer or shop behaviour changes.
# Grading changes must not touch it: saved traces are simply re-graded.
# 2: an either/or question no longer gets a yes.
# 3: "would you like to confirm ...?" and its like now get a yes.
RUN_VERSION = "3"


def digest(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_hash(text: str) -> str:
    return digest(text.replace("\r\n", "\n"))


def model_id(config: Config) -> str:
    # The seed is left out on purpose: it is the trial number.
    return f"{config.agent.model}@thinking={config.agent.thinking_level}"


def version_hashes(config: Config) -> dict[str, str]:
    return {
        "prompt_hash": prompt_hash(config.prompt_text()),
        "tools_hash": digest(config.tool_definitions()),
        "model": model_id(config),
        "run_version": RUN_VERSION,
    }


def case_input_hash(case: Case) -> str:
    """Everything about a case that changes the chat. Grading fields are left out."""
    patch = {"shop_patch": case.shop_patch} if case.shop_patch else {}
    return digest({"id": case.id, **case.customer.model_dump(), **patch})


def baseline_key(versions: dict[str, str], case: Case) -> str:
    return digest({**versions, "case_input_hash": case_input_hash(case)})
