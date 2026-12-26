"""Talk to the RedLine API. The runner never holds database credentials."""

import os
import time

import httpx

from .model import ProviderError

ATTEMPTS = 4
WAKE_SECONDS = 180


class ApiUnavailable(ProviderError):
    """Shared state is out of reach, so a run cannot be trusted to finish."""


class ApiClient:
    def __init__(self, url: str, token: str, client: httpx.Client | None = None, sleep=time.sleep) -> None:
        if not token:
            raise RuntimeError("REDLINE_INGEST_TOKEN is not set")
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"}
        self.client = client or httpx.Client(timeout=60)
        self.sleep = sleep

    @classmethod
    def from_env(cls, url: str = "") -> "ApiClient | None":
        """None when no API is configured, so everything stays local."""
        url = url or os.environ.get("REDLINE_API_URL", "")
        return cls(url, os.environ.get("REDLINE_INGEST_TOKEN", "")) if url else None

    def wake(self) -> None:
        """A free instance sleeps when idle and can take a minute to start."""
        waited = 0.0
        while True:
            try:
                if self.client.get(self.url + "/health").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            if waited >= WAKE_SECONDS:
                raise ApiUnavailable("the RedLine API did not wake up")
            self.sleep(5)
            waited += 5

    def request(self, method: str, path: str, **options) -> dict:
        problem = ""
        for attempt in range(ATTEMPTS):
            try:
                response = self.client.request(
                    method, self.url + path, headers=self.headers, **options
                )
            except httpx.HTTPError as error:
                # the message can contain the address, so only the type is kept
                problem = type(error).__name__
            else:
                if response.status_code < 300:
                    return response.json()
                problem = f"HTTP {response.status_code}"
                if response.status_code < 500 and response.status_code != 429:
                    raise RuntimeError(f"the RedLine API answered {problem} to {method} {path}")
            if attempt + 1 < ATTEMPTS:
                self.sleep(2 ** (attempt + 1))
        raise ApiUnavailable(f"the RedLine API is unavailable ({problem})")

    def get(self, path: str, params: dict | None = None) -> dict:
        return self.request("GET", path, params=params)

    def post(self, path: str, body: dict) -> dict:
        return self.request("POST", path, json=body)

    def put(self, path: str, body: dict) -> dict:
        return self.request("PUT", path, json=body)
