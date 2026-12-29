# RedLine

A release gate for AI agents.

**Live site: https://redline-gate-xi.vercel.app**

## The problem

One edit to an agent's prompt can make it skip a confirmation, pick the wrong
refund method or use more tokens, while every ordinary test stays green. Reading
a few replies by hand does not catch it.

RedLine runs a set of practice customers against the agent on every pull request,
grades what the agent did to the database with plain code, and blocks the merge
when the new version keeps breaking something the old one did not. The sample
agent it guards lives in
[redline-demo-shop](https://github.com/nandacode2003/redline-demo-shop).

## Architecture

```mermaid
flowchart LR
  PR[Pull request on the agent] --> Gate[GitHub Action running the engine]
  Gate --> Shop[Fresh in-memory shop per chat]
  Gate --> Agent[Gemini, through Cloudflare AI Gateway]
  Gate --> Judge[Judge model on Groq, warns only]
  Gate --> Comment[Comment and check on the pull request]
  Gate --> API[FastAPI on Render]
  API --> DB[(Neon Postgres: chats, runs, quota counts)]
  Gate --> Traces[LangSmith: failed chats]
  DB --> Export[Export script] --> Site[Next.js site on Vercel]
```

| Part | Where |
|---|---|
| Engine and CLI (Python 3.12, Pydantic, `uv`) | [src/redline/](src/redline/) |
| API | [src/redline_api/](src/redline_api/) |
| GitHub Action | [action.yml](action.yml) |
| Website and dashboard | [web/](web/) |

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

## Results

All from saved runs on the demo shop: 30 cases, `gemini-3.5-flash-lite`, graded
with the rule above.

| Run | Verdict | What happened |
|---|---|---|
| Original prompt against itself, first try | pass | Raised two false alarms when it ran. They led to a fix in the scripted customer and to the 3-of-3 rule, and the same saved chats now pass |
| [PR #2](https://github.com/nandacode2003/redline-demo-shop/pull/2), four edits to shorten the prompt | blocked | retail-093 |
| PR #2, only the opening line changed | blocked | retail-090 went over its token limit in 3 of 3 runs. The Blame Finder confirmed the edit: 3 of 3 with it, 0 of 3 without |
| Final test A: [confirmation removed on purpose](https://github.com/nandacode2003/redline-demo-shop/pull/10) | blocked, as expected | retail-017 changed an address without a yes in 3 of 3 runs. All 19 cases that ran made a change without a yes |
| Final test B: original against itself, fresh chats | blocked, **expected pass** | retail-044, a false alarm |

The comments on GitHub show the verdict under the rule in force when each run was
made, so PR #2 lists more blocking cases there than here.

The judge agreed with a person on 31 of 40 chats overall, with a Cohen's kappa
near zero, and often changed its choice when two answers swapped places. That is
why it only warns.

## Known limits

- **Three repeats do not rule out bad luck.** In final test B, retail-044 failed
  3 of 3 fresh chats on the unchanged prompt, after passing 3 of 3 in saved
  ones. The agent wrongly decided that a $17.00 gift card could not receive a
  $17.99 refund. In one of those chats the scripted customer also took "or would
  you like to proceed with something else?" as a goodbye and sent no reply.
- **A tight call limit can leave most cases undecided.** With `stop_after_blocking`
  set, cases run one at a time, and the calls meant to be kept for the Blame
  Finder go to first runs of later cases. In final test A only one case was
  repeated enough to block, and the Blame Finder got no calls. Its comment then
  reads "broke 0 of 0 runs", which means it did not run.
- Cases left undecided by the limit are listed as `INFRA_THROTTLED`.
- One demo shop and one agent model. Nothing here shows how well it works elsewhere.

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

## Credit

The demo shop's data, policy and tools, and the cases, are adapted from
[tau-bench](https://github.com/sierra-research/tau2-bench) retail (© Sierra
Research, MIT). The results are not an official tau-bench score.

## Licence

MIT.
