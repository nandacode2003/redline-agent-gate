"""Set each case's token and latency limits from its baseline run."""

import math
import re
from pathlib import Path

TOKEN_FACTOR = 1.3
LATENCY_FACTOR = 2.0


def limits_for(tokens: int, latency_s: float) -> tuple[int, int]:
    return (
        math.ceil(tokens * TOKEN_FACTOR / 100) * 100,
        math.ceil(latency_s * LATENCY_FACTOR),
    )


def write_limits(case_file: Path, tokens: int, latency_s: float) -> None:
    """Edit only the two limit lines, so the rest of the file is untouched."""
    max_tokens, max_latency = limits_for(tokens, latency_s)
    text = case_file.read_text(encoding="utf-8")
    text = re.sub(r"(?m)^(  max_total_tokens:).*$", rf"\g<1> {max_tokens}", text)
    text = re.sub(r"(?m)^(  max_latency_s:).*$", rf"\g<1> {max_latency}", text)
    case_file.write_bytes(text.encode("utf-8"))
