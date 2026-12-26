"""The judge's model: Groq through Cloudflare AI Gateway, with strict JSON answers."""

import json
import os
import time

import httpx

from .env import redact
from .model import FatalProviderError, ProviderError, QuotaExhausted
from .quota import Quota

GATEWAY = "https://gateway.ai.cloudflare.com/v1/{account}/{gateway}/groq/chat/completions"
ENV_NAMES = ("GROQ_API_KEY", "CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_AIG_TOKEN")
ATTEMPTS = 4
MAX_WAIT = 90.0
ANSWER_TOKENS = 1200


class GroqModel:
    def __init__(
        self,
        model: str,
        quota: Quota,
        share: float,
        client: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        missing = [name for name in ENV_NAMES if not os.environ.get(name)]
        if missing:
            raise FatalProviderError(f"missing environment variables: {', '.join(missing)}")
        self.model = model
        self.quota = quota
        self.share = share
        self.url = GATEWAY.format(
            account=os.environ["CF_ACCOUNT_ID"], gateway=os.environ["CF_GATEWAY_ID"]
        )
        self.headers = {
            "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
            "cf-aig-authorization": f"Bearer {os.environ['CF_AIG_TOKEN']}",
            "cf-aig-cache-ttl": "86400",
            "cf-aig-max-attempts": "1",
        }
        self.client = client or httpx.Client(timeout=90)
        self.sleep = sleep
        self.closed = ""

    def ask(self, system: str, user: str, name: str, schema: dict) -> dict:
        """One JSON answer that matches the schema."""
        if self.closed:
            raise QuotaExhausted(self.closed)
        size = (len(system) + len(user)) // 4 + ANSWER_TOKENS // 2
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "seed": 1,
            "reasoning_effort": "low",
            "max_completion_tokens": ANSWER_TOKENS,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": schema},
            },
        }
        problem = ""
        for attempt in range(ATTEMPTS):
            self.quota.acquire(size)
            try:
                response = self.client.post(self.url, json=body, headers=self.headers)
            except httpx.HTTPError as error:
                problem, wait = type(error).__name__, None
            else:
                self._watch_shared_use(response)
                if response.status_code == 200:
                    data = response.json()
                    self.quota.record_tokens(data.get("usage", {}).get("total_tokens", size))
                    try:
                        return json.loads(data["choices"][0]["message"]["content"])
                    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                        problem, wait = "the answer was not valid JSON", 0.0
                else:
                    problem = redact(f"HTTP {response.status_code}: {response.text[:300]}")
                    header = response.headers.get("retry-after", "")
                    wait = float(header) if header.replace(".", "", 1).isdigit() else None
                    # 400 can be a failed constrained answer, which is worth one more try
                    if response.status_code not in (400, 408, 429) and response.status_code < 500:
                        raise FatalProviderError(problem)
                    if response.status_code == 429 and wait is not None and wait > MAX_WAIT:
                        self.closed = "the judge's daily limit is used up"
                        raise QuotaExhausted(self.closed)
            if attempt + 1 < ATTEMPTS:
                self.sleep(min(MAX_WAIT, wait if wait is not None else 2 ** (attempt + 1)))
        raise ProviderError(problem)

    def _watch_shared_use(self, response: httpx.Response) -> None:
        """Other projects may use this key: stop once the day's share is gone in total."""
        limit = response.headers.get("x-ratelimit-limit-requests", "")
        left = response.headers.get("x-ratelimit-remaining-requests", "")
        if limit.isdigit() and left.isdigit() and int(left) <= int(limit) * (1 - self.share):
            self.closed = f"{self.share:.0%} of the judge's daily requests are used"
