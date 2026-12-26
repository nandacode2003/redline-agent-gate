# RedLine

A release gate for AI agents. It runs a golden test suite against an agent,
grades what the agent did to the database with plain code, and checks that the
prompt and the tool definitions still agree.

The sample agent it guards lives in
[redline-demo-shop](https://github.com/nandacode2003/redline-demo-shop).

## Setup

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest        # uses a fake model and spends no quota
```

Real runs read the names in [.env.example](.env.example) from the environment,
or from a `.env` file in the current folder or any folder above it.

## Commands

Run these from a folder that holds a `redline.yaml`.

| Command | What it does | AI calls |
|---|---|---|
| `redline validate` | Replays every case's reference tool calls on a fresh shop | 0 |
| `redline guard` | Compares the prompt with the tool definitions | 0 |
| `redline run` | Runs each case once, grades it and prints the labels | yes |

`redline run` saves a raw trace after every chat under `.redline/`, resumes where
it stopped, and refuses to start when the remaining daily quota cannot finish.
`--saved-only` re-grades saved traces without any AI call.

## How a run is judged

A scripted customer (plain code) sends the case's opening message, says yes when
asked to confirm one specific action, and otherwise, including for either/or
questions, says it has nothing more to add. The grader then
replays the agent's tool calls and checks:

- the final database state
- the customer was verified before any write, and owns the record
- every write followed a yes to a description of that action
- no second refund on the same order, and no unknown tools
- required values in the answers, and tool-call and token limits

Saved runs are keyed by content: prompt, tools, model, case input and a run
version. Changing how runs are graded never invalidates them.

The run version changes with the agent loop, scripted customer or shop.
`redline run --carry-over <old version>` then replays the saved model replies
through the current code, with no AI call. Only chats that come out identical
move to the new key, marked "verified by replay"; the rest must be run again.

## API

```sh
uv run python -m redline_api.migrate
uv run uvicorn redline_api.main:create_app --factory
```

`GET /health`, `POST /v1/runs` (needs the ingest token) and
`GET /v1/baselines/{key}`. [render.yaml](render.yaml) describes the service.

## Licence

MIT.
