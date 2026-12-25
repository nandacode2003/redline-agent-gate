"""Local request counting and pacing for one provider.

The count is kept per Pacific day, which is when the daily quota resets.
"""

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
    ) -> None:
        self.path = Path(path)
        self.rpm = requests_per_minute
        self.tpm = tokens_per_minute
        self.rpd = requests_per_day
        self.clock = clock
        self.sleep = sleep
        self.state = {"day": "", "requests": 0, "recent": []}
        if self.path.is_file():
            self.state.update(json.loads(self.path.read_text(encoding="utf-8")))

    def _today(self) -> str:
        return datetime.fromtimestamp(self.clock(), PACIFIC).date().isoformat()

    def _roll(self) -> None:
        now = self.clock()
        if self.state["day"] != self._today():
            self.state.update(day=self._today(), requests=0)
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
        return max(0, self.rpd - self.used)

    def next_reset(self) -> datetime:
        now = datetime.fromtimestamp(self.clock(), PACIFIC)
        midnight = datetime.combine(now.date() + timedelta(days=1), datetime.min.time(), PACIFIC)
        return midnight.astimezone()

    def wait_turn(self) -> float:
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
            if recent and sum(r[1] for r in recent) >= self.tpm * 0.9:
                delay = max(delay, recent[0][0] + 60.5 - now)
            if delay <= 0:
                return waited
            self.sleep(delay)
            waited += delay

    def record_request(self) -> None:
        """Count every attempt, including ones that fail."""
        self._roll()
        self.state["requests"] += 1
        self.state["recent"].append([self.clock(), 0])
        self._save()

    def record_tokens(self, tokens: int) -> None:
        if self.state["recent"]:
            self.state["recent"][-1][1] = tokens
            self._save()

    def exhaust(self) -> None:
        self._roll()
        self.state["requests"] = self.rpd
        self._save()
