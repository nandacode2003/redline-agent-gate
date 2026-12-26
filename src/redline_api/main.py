"""FastAPI app: results, baselines, saved chats and the shared quota count."""

import hmac
import logging
import os
from typing import Annotated, Literal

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
    report: dict | None = None
    blame: dict | None = None


Key = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ChatKeys(Strict):
    keys: list[Key] = Field(min_length=1, max_length=50)


class Chat(BaseModel):
    model_config = ConfigDict(extra="allow")
    key: Key
    trial: int = Field(ge=1)
    case_id: str
    events: list[dict]


class QuotaSlot(Strict):
    model: str = Field(min_length=1, max_length=100)
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    tokens: int = Field(default=0, ge=0)


class QuotaReport(QuotaSlot):
    at_least: int = Field(default=0, ge=0)


class QuotaGrant(QuotaSlot):
    per_day: int = Field(ge=0)
    tokens_per_day: int | None = Field(default=None, ge=0)
    spacing: float = Field(ge=0, le=120)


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

    @app.post("/v1/chats/lookup", dependencies=[Depends(authorised)])
    def find_chats(wanted: ChatKeys) -> dict:
        return {"chats": database(repository.find_chats, wanted.keys)}

    @app.post("/v1/chats", dependencies=[Depends(authorised)])
    def save_chat(chat: Chat) -> dict:
        return {"chat": database(repository.save_chat, chat.model_dump())}

    @app.get("/v1/quota", dependencies=[Depends(authorised)])
    def quota(model: str, day: str) -> dict:
        return database(repository.quota, model, day)

    @app.post("/v1/quota/report", dependencies=[Depends(authorised)])
    def quota_report(body: QuotaReport) -> dict:
        return database(repository.quota_report, body.model, body.day, body.at_least, body.tokens)

    @app.post("/v1/quota/grant", dependencies=[Depends(authorised)])
    def quota_grant(body: QuotaGrant) -> dict:
        return database(
            repository.quota_grant,
            body.model,
            body.day,
            body.per_day,
            body.tokens_per_day,
            body.spacing,
            body.tokens,
        )

    @app.get("/v1/judge/{key}", dependencies=[Depends(authorised)])
    def judge_result(key: Key) -> dict:
        return {"result": database(repository.judge_result, key)}

    @app.put("/v1/judge/{key}", dependencies=[Depends(authorised)])
    def save_judge_result(key: Key, result: dict) -> dict:
        database(repository.save_judge_result, key, result)
        return {"saved": True}

    return app

