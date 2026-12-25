"""FastAPI app: health, ingest results, fetch a baseline."""

import hmac
import logging
import os
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from redline.env import load_env, redact

from .db import Repository

log = logging.getLogger("redline_api")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Version(Strict):
    prompt_hash: str
    tools_hash: str
    model: str
    run_version: str


class GradeIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    passed: bool


class Result(Strict):
    case_id: str
    baseline_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    case_input_hash: str
    definition: dict
    label: str
    grade: GradeIn
    trace: dict


class Run(Strict):
    suite: str = Field(min_length=1, max_length=100)
    kind: Literal["baseline", "pr"]
    trial: int = Field(ge=1)
    version: Version
    results: list[Result] = Field(max_length=200)


def create_app(repository=None, token: str | None = None) -> FastAPI:
    if repository is None or token is None:
        load_env()
        repository = repository or Repository(os.environ.get("DATABASE_URL", ""))
        token = token if token is not None else os.environ.get("REDLINE_INGEST_TOKEN", "")
    app = FastAPI(title="RedLine API")

    def authorised(authorization: str = Header(default="")) -> None:
        sent = authorization.removeprefix("Bearer ").encode()
        if not token or not hmac.compare_digest(sent, token.encode()):
            raise HTTPException(401, "a valid ingest token is required")

    def database(call, *args):
        try:
            return call(*args)
        except psycopg.Error as error:
            log.error("database error: %s", redact(str(error)))
            raise HTTPException(503, "the database is unavailable") from None

    @app.get("/health")
    def health() -> dict:
        # no database call, so health checks do not keep the database awake
        return {"status": "ok"}

    @app.post("/v1/runs", status_code=201, dependencies=[Depends(authorised)])
    def ingest(run: Run) -> dict:
        return database(repository.save_run, run.model_dump())

    @app.get("/v1/baselines/{key}")
    def baseline(key: str) -> dict:
        runs = database(repository.baseline, key)
        if not runs:
            raise HTTPException(404, "no baseline for this key")
        return {"baseline_key": key, "runs": runs}

    return app


app = create_app()
