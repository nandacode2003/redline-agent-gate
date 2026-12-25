"""Matching whole values in agent messages."""

import re
from decimal import Decimal

_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w]|\.\d)")


def normalise(text: str) -> str:
    text = re.sub(r"[*`]", "", str(text)).replace("’", "'").lower()
    text = re.sub(r"[$€£₹]", "", text)
    return re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)


def contains_value(text: str, value: str) -> bool:
    """True when the whole value appears: "60" matches "$60.00", not "160"."""
    haystack = normalise(text)
    needle = normalise(value).strip()
    if not needle:
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?", needle):
        target = Decimal(needle)
        return any(Decimal(found) == target for found in _NUMBER.findall(haystack))
    tokens = re.findall(r"\d+(?:\.\d+)?|[a-z]+|[^\sa-z\d-]", needle)
    pattern = r"[\s\-]*".join(map(re.escape, tokens))
    before = r"(?<![a-z0-9])" + (r"(?<!\d\.)" if needle[0].isdigit() else "")
    after = r"(?![a-z0-9])" if needle[-1].isalnum() else ""
    return re.search(before + pattern + after, haystack) is not None


def mentions(text: str, name: str) -> bool:
    """Looser test for a detail in a confirmation message."""
    haystack = normalise(text)
    needle = normalise(name).strip()
    if re.fullmatch(r"\d+\.\d+", needle):
        return contains_value(text, name)
    return needle in haystack
