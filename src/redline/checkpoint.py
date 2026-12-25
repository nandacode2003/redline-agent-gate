"""Raw traces on disk, one file per case key and trial."""

import json
from pathlib import Path


class Store:
    def __init__(self, root: Path) -> None:
        self.root = Path(root) / "runs"

    def path(self, key: str, trial: int) -> Path:
        return self.root / key[:32] / f"trial-{trial}.json"

    def load(self, key: str, trial: int) -> dict | None:
        path = self.path(key, trial)
        if not path.is_file():
            return None
        trace = json.loads(path.read_text(encoding="utf-8"))
        return trace if trace.get("key") == key else None

    def save(self, trace: dict) -> None:
        path = self.path(trace["key"], trace["trial"])
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(trace, indent=1), encoding="utf-8")
        temporary.replace(path)

    def model_calls(self) -> list[int]:
        """Calls per saved chat, to estimate what a run will cost."""
        counts = []
        for path in self.root.glob("*/trial-*.json"):
            events = json.loads(path.read_text(encoding="utf-8"))["events"]
            counts.append(sum(e["type"] == "model" for e in events))
        return counts
