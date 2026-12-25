"""Gemini through Cloudflare AI Gateway. One pinned model, never a fallback."""

import os
import random
import re
import time

import httpx

from .env import redact
from .model import FatalProviderError, ModelResponse, ProviderError, QuotaExhausted
from .quota import Quota

GATEWAY = (
    "https://gateway.ai.cloudflare.com/v1/{account}/{gateway}/google-ai-studio"
    "/v1beta/models/{model}:generateContent"
)
ATTEMPTS = 5
MAX_WAIT = 120.0
ENV_NAMES = ("GEMINI_API_KEY", "CF_ACCOUNT_ID", "CF_GATEWAY_ID", "CF_AIG_TOKEN")


def _retry_after(response: httpx.Response) -> float | None:
    header = response.headers.get("retry-after", "")
    if header.replace(".", "", 1).isdigit():
        return float(header)
    found = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', response.text)
    return float(found.group(1)) if found else None


def _message(response: httpx.Response) -> str:
    try:
        body = response.json()
        body = body[0] if isinstance(body, list) else body
        error = body.get("error", body)
        text = error.get("message", str(error)) if isinstance(error, dict) else str(error)
    except (ValueError, KeyError, IndexError, AttributeError):
        text = response.text
    return redact(f"HTTP {response.status_code}: {text[:300]}")


class GeminiModel:
    def __init__(
        self,
        model: str,
        thinking_level: str,
        quota: Quota,
        client: httpx.Client | None = None,
        sleep=time.sleep,
    ) -> None:
        missing = [name for name in ENV_NAMES if not os.environ.get(name)]
        if missing:
            raise FatalProviderError(f"missing environment variables: {', '.join(missing)}")
        self.url = GATEWAY.format(
            account=os.environ["CF_ACCOUNT_ID"],
            gateway=os.environ["CF_GATEWAY_ID"],
            model=model,
        )
        self.headers = {
            "x-goog-api-key": os.environ["GEMINI_API_KEY"],
            "cf-aig-authorization": f"Bearer {os.environ['CF_AIG_TOKEN']}",
            # agent calls must be fresh, and hidden retries would spend quota
            "cf-aig-skip-cache": "true",
            "cf-aig-max-attempts": "1",
        }
        self.thinking_level = thinking_level
        self.quota = quota
        self.client = client or httpx.Client(timeout=90)
        self.sleep = sleep

    def body(self, system: str, contents: list[dict], tools: list[dict], seed: int) -> dict:
        declarations = []
        for tool in tools:
            declaration = {"name": tool["name"], "description": tool["description"]}
            if tool.get("parameters", {}).get("properties"):
                declaration["parameters"] = tool["parameters"]
            declarations.append(declaration)
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": declarations}],
            "generationConfig": {
                "seed": seed,
                "thinkingConfig": {"thinkingLevel": self.thinking_level},
            },
        }

    def generate(
        self, system: str, contents: list[dict], tools: list[dict], seed: int
    ) -> ModelResponse:
        body = self.body(system, contents, tools, seed)
        problem = ""
        for attempt in range(ATTEMPTS):
            if self.quota.remaining <= 0:
                raise QuotaExhausted("the daily request quota is used up")
            self.quota.wait_turn()
            self.quota.record_request()
            started = time.perf_counter()
            try:
                response = self.client.post(self.url, json=body, headers=self.headers)
            except httpx.HTTPError as error:
                # the message can contain the URL, so only the type is kept
                problem, wait = type(error).__name__, None
            else:
                if response.status_code == 200:
                    return self._parse(response, time.perf_counter() - started)
                problem, wait = _message(response), _retry_after(response)
                if response.status_code == 429 and "PerDay" in response.text:
                    self.quota.exhaust()
                    raise QuotaExhausted(problem)
                if response.status_code not in (408, 429) and response.status_code < 500:
                    raise FatalProviderError(problem)
            if attempt + 1 < ATTEMPTS:
                backoff = 2 ** (attempt + 1)
                delay = wait if wait is not None else backoff
                if delay > MAX_WAIT:
                    break
                self.sleep(delay + random.uniform(0, 1))
        raise ProviderError(problem)

    def _parse(self, response: httpx.Response, latency: float) -> ModelResponse:
        if response.headers.get("cf-aig-cache-status", "").upper() == "HIT":
            raise ProviderError("the gateway served a cached answer for an agent call")
        data = response.json()
        usage = data.get("usageMetadata", {})
        counts = {
            "prompt": usage.get("promptTokenCount", 0),
            "output": usage.get("candidatesTokenCount", 0),
            "thoughts": usage.get("thoughtsTokenCount", 0),
            "total": usage.get("totalTokenCount", 0),
        }
        self.quota.record_tokens(counts["total"])
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("the response had no candidate")
        candidate = candidates[0]
        return ModelResponse(
            parts=candidate.get("content", {}).get("parts", []),
            usage=counts,
            finish_reason=candidate.get("finishReason", ""),
            latency_s=latency,
        )
