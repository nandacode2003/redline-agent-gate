"""Request counting and pacing for one model.

The count is kept per quota day. `SharedQuota` keeps it in the RedLine API, so a
laptop and a CI job spend from the same allowance.
"""

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .api_client import ApiClient
from .model import QuotaExhausted

PACIFIC = ZoneInfo("America/Los_Angeles")


class Quota:
    def __init__(
        self,
        path: Path,
        requests_per_minute: int,
        tokens_per_minute: int,
        requests_per_day: int,
        clock=time.time,
        sleep=time.sleep,
        tokens_per_day: int | None = None,
        zone: ZoneInfo = PACIFIC,
    ) -> None:
        self.path = Path(path)
        self.rpm = requests_per_minute
        self.tpm = tokens_per_minute
        self.rpd = requests_per_day
        self.tpd = tokens_per_day
        self.zone = zone
        self.clock = clock
        self.sleep = sleep
        self.spent = 0  # requests made by this process
        self.cap: int | None = None  # requests this process may make, if limited
        self.state = {"day": "", "requests": 0, "tokens": 0, "recent": [], "refused": False}
        if self.path.is_file():
            self.state.update(json.loads(self.path.read_text(encoding="utf-8")))

    def _today(self) -> str:
        return datetime.fromtimestamp(self.clock(), self.zone).date().isoformat()

    def _roll(self) -> None:
        now = self.clock()
        if self.state["day"] != self._today():
            self.state.update(day=self._today(), requests=0, tokens=0, refused=False)
        self.state["recent"] = [r for r in self.state["recent"] if now - r[0] < 60]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state), encoding="utf-8")
        temporary.replace(self.path)

    @property
    def used(self) -> int:
        self._roll()
        return self.state["requests"]

    @property
    def remaining(self) -> int:
        used = self.used
        if self.refused:
            return 0
        if self.tpd is not None and self.state["tokens"] >= self.tpd:
            return 0
        left = self.rpd - used
        if self.cap is not None:
            left = min(left, self.cap - self.spent)
        return max(0, left)

    @property
    def why_stopped(self) -> str:
        if self.cap is not None and self.spent >= self.cap:
            return "the call limit for this run is used up"
        return "the daily quota is used up"

    @property
    def refused(self) -> bool:
        """The provider said today's limit is used up. The count stays what was sent."""
        self._roll()
        return self.state["refused"]

    def fits(self, tokens: int) -> bool:
        """Whether one more request of about this size is within today's limits."""
        if self.remaining <= 0:
            return False
        return self.tpd is None or self.state["tokens"] + tokens <= self.tpd

    def acquire(self, tokens: int = 0) -> None:
        """Wait for a turn and count one request, or refuse."""
        if not self.fits(tokens):
            raise QuotaExhausted(self.why_stopped)
        self.wait_turn(tokens)
        self.record_request()

    def next_reset(self) -> datetime:
        now = datetime.fromtimestamp(self.clock(), self.zone)
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), self.zone)
        return midnight.astimezone()

    def wait_turn(self, tokens: int = 0) -> float:
        """Sleep until one more request fits the per-minute limits."""
        waited = 0.0
        while True:
            self._roll()
            now, recent = self.clock(), self.state["recent"]
            delay = 0.0
            if recent:
                # spread requests evenly instead of bursting
                delay = recent[-1][0] + 60 / self.rpm + 0.1 - now
            if len(recent) >= self.rpm:
                delay = max(delay, recent[-self.rpm][0] + 60.5 - now)
            if recent and sum(r[1] for r in recent) + tokens >= self.tpm * 0.9:
                delay = max(delay, recent[0][0] + 60.5 - now)
            if delay <= 0:
                return waited
            self.sleep(delay)
            waited += delay

    def record_request(self) -> None:
        """Count every attempt, including ones that fail."""
        self._roll()
        self.spent += 1
        self.state["requests"] += 1
        self.state["recent"].append([self.clock(), 0])
        self._save()

    def record_tokens(self, tokens: int) -> None:
        if self.state["recent"]:
            self.state["recent"][-1][1] = tokens
        self.state["tokens"] += tokens
        self._save()

    def exhaust(self) -> None:
        self._roll()
        self.state["refused"] = True
        self._save()


class SharedQuota(Quota):
    """The same allowance, counted by the API. The local file is only a mirror."""

    def __init__(self, api: ApiClient, model: str, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.api = api
        self.model = model
        self._roll()
        self.unsent = 0  # tokens the API has not been told about
        # requests made before the count was shared still count
        self._mirror(self._report(at_least=self.state["requests"]))
        if api.get("/v1/quota", self._refusals())["used"]:
            self.state["refused"] = True
            self._save()

    def _slot(self) -> dict:
        return {"model": self.model, "day": self._today()}

    def _refusals(self) -> dict:
        return {"model": f"refused-{self.model}", "day": self._today()}

    def _report(self, at_least: int = 0) -> dict:
        tokens, self.unsent = self.unsent, 0
        return self.api.post("/v1/quota/report", {**self._slot(), "at_least": at_least, "tokens": tokens})

    def _mirror(self, answer: dict) -> None:
        self._roll()
        self.state.update(requests=answer["used"], tokens=answer["tokens"])
        self._save()

    @property
    def used(self) -> int:
        self._mirror(self._report() if self.unsent else self.api.get("/v1/quota", self._slot()))
        return self.state["requests"]

    def acquire(self, tokens: int = 0) -> None:
        if not self.fits(tokens):
            raise QuotaExhausted(self.why_stopped)
        self._wait_for_tokens(tokens)
        unsent, self.unsent = self.unsent, 0
        answer = self.api.post(
            "/v1/quota/grant",
            {
                **self._slot(),
                "per_day": self.rpd,
                "tokens_per_day": self.tpd,
                "spacing": 60 / self.rpm + 0.1,
                "tokens": unsent,
            },
        )
        self._mirror(answer)
        if not answer["granted"]:
            raise QuotaExhausted(self.why_stopped)
        self.spent += 1
        if answer["wait_s"] > 0:
            self.sleep(answer["wait_s"])
        self.state["recent"].append([self.clock(), 0])

    def _wait_for_tokens(self, tokens: int) -> None:
        """The per-minute token limit, as far as this machine can see it."""
        while True:
            self._roll()
            recent = self.state["recent"]
            if not recent or sum(r[1] for r in recent) + tokens < self.tpm * 0.9:
                return
            self.sleep(max(0.5, recent[0][0] + 60.5 - self.clock()))

    def record_tokens(self, tokens: int) -> None:
        self.unsent += tokens
        super().record_tokens(tokens)

    def flush(self) -> None:
        if self.unsent:
            self._mirror(self._report())

    def exhaust(self) -> None:
        super().exhaust()
        self.api.post("/v1/quota/report", {**self._refusals(), "at_least": 1, "tokens": 0})
        self.flush()
