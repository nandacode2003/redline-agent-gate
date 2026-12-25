"""Drift guard: the prompt against the tool definitions. No AI calls.

Conventions checked, one bullet or sentence per line:
- tool names are written in backticks
- `name` (list) or (text) states an argument's type
- `'value'` is an enum value of an argument
"""

import re

_TOKEN = re.compile(r"`([^`\n]+)`")
_TYPED = re.compile(r"`(\w+)`\s*\((text|string|list|array|number|integer|boolean)\)")
_CALL = re.compile(r"(\w+)\((.*)\)")
_IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*")
_QUOTED = re.compile(r"""(['"])(.+)\1""")
_TYPES = {"text": "string", "list": "array"}


def check_prompt(prompt: str, tools: list[dict]) -> list[str]:
    arguments = {t["name"]: t.get("parameters", {}).get("properties", {}) for t in tools}
    all_arguments: dict[str, list[dict]] = {}
    enums: dict[tuple[str, str], list[str]] = {}
    for tool, properties in arguments.items():
        for name, schema in properties.items():
            all_arguments.setdefault(name, []).append(schema)
            if "enum" in schema:
                enums[(tool, name)] = schema["enum"]
    errors: list[str] = []
    quoted: set[str] = set()

    for number, line in enumerate(prompt.splitlines(), start=1):
        def error(message: str) -> None:
            errors.append(f"line {number}: {message}")

        tokens = _TOKEN.findall(line)
        named = [t for t in tokens if t in arguments]
        identifiers = [t for t in tokens if _IDENTIFIER.fullmatch(t) and t not in arguments]

        for token in tokens:
            call = _CALL.fullmatch(token)
            value = _QUOTED.fullmatch(token)
            if call:
                tool, inside = call.groups()
                if tool not in arguments:
                    error(f"unknown tool `{tool}`")
                    continue
                for item in filter(None, (p.strip() for p in inside.split(","))):
                    name, _, kind = (s.strip() for s in item.partition(":"))
                    if name not in arguments[tool]:
                        error(f"`{tool}` has no argument `{name}`")
                    elif kind and _TYPES.get(kind, kind) != arguments[tool][name]["type"]:
                        error(f"`{name}` of `{tool}` is {arguments[tool][name]['type']}, not {kind}")
            elif value:
                text = value.group(2)
                quoted.add(text)
                relevant = [
                    values
                    for (tool, name), values in enums.items()
                    if name in identifiers or tool in named
                ] or list(enums.values())
                if not any(text in values for values in relevant):
                    error(f"'{text}' is not an allowed value in the tool definitions")
            elif token in identifiers:
                if named:
                    if not any(token in arguments[tool] for tool in named):
                        error(f"`{token}` is not an argument of {', '.join(named)}")
                elif "_" in token and token not in all_arguments:
                    error(f"unknown tool or argument `{token}`")

        for name, kind in _TYPED.findall(line):
            candidates = [arguments[t][name] for t in named if name in arguments[t]]
            candidates = candidates or all_arguments.get(name, [])
            expected = _TYPES.get(kind, kind)
            if not candidates:
                error(f"unknown argument `{name}`")
            elif all(schema["type"] != expected for schema in candidates):
                error(f"`{name}` is {candidates[0]['type']}, not {kind}")

        outside = _TOKEN.sub(" ", line)
        for tool in arguments:
            if "_" in tool and re.search(rf"\b{tool}\b", outside):
                error(f"tool name {tool} must be in backticks")

    for (tool, name), values in enums.items():
        missing = [v for v in values if v not in quoted]
        if missing and len(missing) < len(values):
            errors.append(f"`{name}` of `{tool}`: prompt leaves out {', '.join(map(repr, missing))}")
    return errors
