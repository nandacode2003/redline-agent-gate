"""Raw traces on disk, one file per case key and trial.

`SyncedStore` also keeps them in the RedLine API, so a chat run on one machine
is reused on another, and a CI job can resume after its disk is wiped.
"""

import json
from pathlib import Path

from .api_client import ApiClient

LOOKUP_BATCH = 10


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

    def prefetch(self, keys: list[str]) -> None:
        """Nothing to do for a local store."""

    def save(self, trace: dict) -> dict:
        """Write a trace and return the one that was kept."""
        path = self.path(trace["key"], trace["trial"])
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(trace, indent=1), encoding="utf-8")
        temporary.replace(path)
        return trace

    def all(self) -> list[dict]:
        paths = sorted(self.root.glob("*/trial-*.json"))
        return [json.loads(path.read_text(encoding="utf-8")) for path in paths]

    def model_calls(self) -> list[int]:
        """Calls per saved chat, to estimate what a run will cost."""
        return [sum(e["type"] == "model" for e in trace["events"]) for trace in self.all()]


class SyncedStore(Store):
    def __init__(self, root: Path, api: ApiClient) -> None:
        super().__init__(root)
        self.api = api
        self.known: set[str] = set()  # keys already compared with the API

    def prefetch(self, keys: list[str]) -> None:
        wanted = [k for k in dict.fromkeys(keys) if k not in self.known]
        for start in range(0, len(wanted), LOOKUP_BATCH):
            batch = wanted[start : start + LOOKUP_BATCH]
            found = self.api.post("/v1/chats/lookup", {"keys": batch})["chats"]
            shared = {(t["key"], t["trial"]) for t in found}
            for trace in found:
                super().save(trace)
            for key in batch:
                # chats saved here while the API was away
                for path in self.path(key, 1).parent.glob("trial-*.json"):
                    trace = json.loads(path.read_text(encoding="utf-8"))
                    if trace["key"] == key and (key, trace["trial"]) not in shared:
                        self.api.post("/v1/chats", trace)
            self.known.update(batch)

    def load(self, key: str, trial: int) -> dict | None:
        self.prefetch([key])
        return super().load(key, trial)

    def save(self, trace: dict) -> dict:
        super().save(trace)  # first, so a failed upload loses nothing
        kept = self.api.post("/v1/chats", trace)["chat"]
        return trace if kept == trace else super().save(kept)
