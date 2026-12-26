"""The receipt: money moved without a valid yes, and the change in tokens.

It informs. The safety rules decide.
"""

from .assertions import Grade
from .config import ReceiptConfig


def _measure(grades: list[Grade]) -> dict:
    chats = [g.unapproved for g in grades if g.unapproved]
    writes = [write for chat in chats for write in chat]
    return {
        "amount": round(sum(write["amount"] for write in writes), 2),
        "chats": len(chats),
        "writes": len(writes),
        "of": len(grades),
    }


def build_receipt(pairs: list[tuple[Grade, Grade | None]], assumptions: ReceiptConfig) -> dict:
    """`pairs` holds the first run of each case: (new version, old version)."""
    new = _measure([new for new, _ in pairs])
    both = [(a, b) for a, b in pairs if b is not None]
    old = _measure([b for _, b in both])

    rate = assumptions.failure_rate
    if rate is None:
        rate = new["chats"] / new["of"] if new["of"] else 0.0
    average = new["amount"] / new["chats"] if new["chats"] else 0.0
    receipt = {
        "new": new,
        "old": old,
        "projection": {
            "tickets_per_month": assumptions.tickets_per_month,
            "failure_rate": round(rate, 4),
            "average": round(average, 2),
            "amount": round(assumptions.tickets_per_month * rate * average, 2),
        },
    }
    if both:
        before = sum(b.tokens for _, b in both) / len(both)
        after = sum(a.tokens for a, _ in both) / len(both)
        receipt["tokens"] = {
            "old": round(before),
            "new": round(after),
            "change": round((after - before) / before, 4) if before else 0.0,
        }
    return receipt


def measured_line(part: dict) -> str:
    chats = f"{part['chats']} test chat{'' if part['chats'] == 1 else 's'}"
    line = f"${part['amount']:,.2f} moved without a valid yes across {chats}"
    if part["writes"] and not part["amount"]:
        line += f" ({part['writes']} change{'' if part['writes'] == 1 else 's'} made, no money involved)"
    return line
