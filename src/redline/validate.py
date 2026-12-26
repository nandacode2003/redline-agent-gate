"""Suite checks that cost no AI calls."""

from collections import Counter

from .assertions import expected_state
from .cases import load_cases, load_reference
from .shop import environment_for
from .config import Config
from .hashing import digest


def validate_case(config: Config, case, environment_class) -> list[str]:
    errors: list[str] = []
    environment_class = environment_for(environment_class, case)
    source = case.reference or case.id
    try:
        reference = load_reference(config.path(config.suite.references), source)
    except (OSError, ValueError) as error:
        return [f"reference not readable: {error}"]
    if reference.case != source:
        errors.append(f"reference belongs to {reference.case}")

    names = {t["name"] for t in config.tool_definitions()}
    unknown = [a.name for a in reference.actions if a.name not in names]
    if unknown:
        errors.append(f"reference uses unknown tools: {', '.join(unknown)}")
    try:
        final = expected_state(environment_class, reference)
    except ValueError as error:
        return errors + [str(error)]

    changes = set(config.rules.write_tools) | set(config.rules.handoff_tools)
    acts = any(a.name in changes for a in reference.actions)
    if acts == (final == digest(environment_class.fresh().state())):
        errors.append("final state does not match the kind of reference actions")

    verify = next((a for a in reference.actions if a.name in config.rules.verify_tools), None)
    if verify is None:
        errors.append("reference never verifies the customer")
    else:
        opening = case.customer.opening.lower()
        if not all(str(v).lower() in opening for v in verify.arguments.values()):
            errors.append("the opening does not contain the details used to verify the customer")

    wanted = len(reference.actions) + 3
    if case.limits.max_tool_calls != wanted:
        errors.append(f"max_tool_calls should be {wanted} (reference calls + 3)")
    return errors


def validate_suite(config: Config) -> tuple[dict[str, list[str]], Counter]:
    cases = load_cases(config.path(config.suite.cases))
    if config.suite.sneaky:
        cases += load_cases(config.path(config.suite.sneaky))
    environment_class = config.environment_class()
    errors: dict[str, list[str]] = {}
    if not cases:
        errors["suite"] = ["no cases found"]
    for case_id, count in Counter(c.id for c in cases).items():
        if count > 1:
            errors[case_id] = ["duplicate id"]
    for case in cases:
        problems = validate_case(config, case, environment_class)
        if problems:
            errors.setdefault(case.id, []).extend(problems)
    return errors, Counter(c.policy_area if c.reference is None else "sneaky" for c in cases)
