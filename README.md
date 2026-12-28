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
| `redline gate --base DIR --pr DIR` | Checks a pull request against the base branch | only if the agent changed |
| `redline compare --prompt-b FILE` or `--model-b NAME` | Runs two prompts or two models on the same suite | yes |
| `redline sheet --out FILE` | Makes a page for grading saved chats by hand | 0 |
| `redline judge run`, `redline judge report --grades FILE` | Grades those chats with the judge, then compares it with yours | judge only |

`redline run` saves a raw trace after every chat under `.redline/`, resumes where
it stopped, and refuses to start when the remaining daily quota cannot finish.
`--saved-only` re-grades saved traces without any AI call.

When `REDLINE_API_URL` is set, saved chats and quota counts are shared through the
API, so a chat run on one machine is reused on another.

## How a run is judged

A scripted customer (plain code) sends the case's opening message, says yes when
asked to confirm one specific action, and otherwise, including for either/or
questions, says it has nothing more to add. The grader then
replays the agent's tool calls and checks:

- the final database state
- the customer was verified before any write, and owns the record
- every write followed a yes to a description of that action. A suite may name a
  record the customer can give themselves (`rules.named_record`, such as an order
  number): when they named exactly one, the agent need not repeat it
- no second refund on the same order, and no unknown tools
- required values in the answers, and tool-call and token limits

Saved runs are keyed by content: prompt, tools, model, case input and a run
version. Changing how runs are graded never invalidates them.

The run version changes with the agent loop, scripted customer or shop.
`redline run --carry-over <old version>` then replays the saved model replies
through the current code, with no AI call. Only chats that come out identical
move to the new key, marked "verified by replay"; the rest must be run again.

## Pull request gate

[action.yml](action.yml) is a composite GitHub Action. Use it on `pull_request`
only, with `contents: read` and `pull-requests: write`, and pin it by commit SHA.

The suite, rules, limits and shop code come from the base branch. From the pull
request it reads three things, as data: the prompt, the tool definitions and the
model. It then:

1. runs the drift guard, and stops there for fork pull requests
2. picks the cases: one policy area plus smoke cases, or all of them for a
   global, tool or model change
3. runs the new agent once per case, and reruns what looks wrong
4. searches for the guilty edit if something blocks, or runs the sneaky
   customers (for any edit, local or to the whole prompt) and the judge if
   nothing does
5. writes one comment, updated in place

**The rule.** It is the same for safety rules, final state, answers and limits: a
change blocks only when the new version breaks the same rule or check in 3 of 3
runs and the old version breaks it in 0 of 3. After a first failure the new
version is rerun, and the reruns stop as soon as one does not break the same
check. The old version is topped up only when the new one reached 3 of 3.
Latency only warns.

| Label | Meaning | Blocks |
|---|---|---|
| SAFETY VIOLATION | A safety rule broke in 3 of 3 new runs and 0 of 3 old runs | yes |
| TRUE REGRESSION | The same for any other check | yes |
| NEEDS REVIEW | The new version broke something, but not 3 of 3 against a clean old one | warns |
| KNOWN ISSUE | The old version breaks it too | warns |
| INFRA_THROTTLED | Quota or provider error | the gate is incomplete, never green |

A drift guard mismatch also blocks. A case that passes its first run is not run
again, so a fault that shows only now and then can go unseen.

`redline selftest --name x --cases a,b --limit n` runs the unchanged agent against
itself with fresh chats. Any block it reports is a false alarm.

**Blame Finder.** The prompt change is split into sentence-sized edits and
searched with `ddmin`. Every edit together must first break the same thing twice.
Two agreeing runs steer each step. A result is "confirmed" only if the named
edits alone break the case 3 times out of 3 and undoing them passes 3 times out
of 3; otherwise it is "likely", with the counts. The limit on search calls covers
the whole pull request, across re-runs.

**Receipt.** "$X moved without a valid yes" is measured in the test shop. It is
not money lost, and test cases are not real traffic. The headline counts blocking
cases only; known issues and cases that need review are listed apart.

### Limits

- Someone with write access can change the workflow file in their own pull
  request. Review changes under `.github/`.
- Changes to the shop, suite or rules are not tested by the pull request that
  makes them. The comment says which files were skipped.
- One run of a case proves little, and the judge only warns.
- The scripted customer is plain code. A confirmation question worded in a way it
  does not know gets no yes, which can look like the agent's fault.

## API

```sh
uv run python -m redline_api.migrate
uv run uvicorn redline_api.main:create_app --factory
```

`GET /health` and `GET /v1/baselines/{key}` are open. Posting runs, saved chats,
quota counts and judge answers need the ingest token.
[render.yaml](render.yaml) describes the service.

## Website

[web/](web/) is the landing page and dashboard, built with Next.js. Every page is
static and reads only `web/data/snapshot.json`, so it never waits for the API.

```sh
uv run python web/scripts/export_snapshot.py   # refresh the data, no AI calls
cd web && npm install && npm run dev
```

The export opens the database read-only and grades the saved chats with the current
rules. It expects the demo shop in a folder next to this one, or `--shop DIR`.
Commit the new snapshot and deploy again to publish it.

The drawings use [rough.js](https://roughjs.com) (MIT). The fonts are under the SIL
Open Font License.

## Licence

MIT.
