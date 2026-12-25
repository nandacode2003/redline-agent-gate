"""Send results to the RedLine API. The runner never holds database credentials."""

import os

import httpx


def post_run(api_url: str, payload: dict) -> dict:
    token = os.environ.get("REDLINE_INGEST_TOKEN", "")
    if not token:
        raise RuntimeError("REDLINE_INGEST_TOKEN is not set")
    try:
        response = httpx.post(
            api_url.rstrip("/") + "/v1/runs",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=120,
        )
    except httpx.HTTPError as error:
        raise RuntimeError(f"could not reach the API: {type(error).__name__}") from None
    if response.status_code >= 300:
        raise RuntimeError(f"the API answered HTTP {response.status_code}")
    return response.json()
