# Long-running agents platform

A working slice of a platform for long-running agent workflows at plaintiff law firms, built around medical records follow-up: an agent per task that wakes on events, works through the firm's CMS, and pauses for staff where the firm's rules say so. The design, the primitives and the limits are in [NOTE.md](NOTE.md).

## Quick start

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
cp .env.example .env          # then set ANTHROPIC_API_KEY in .env
uv run python scripts/demo.py --scenario s1
```

`--scenario` takes `s1`, `s2`, `s2p`, `s3`, `s5` or `all`; `--keep` keeps the `var/` data folder for inspection. Each run starts from a fresh `var/`, drives a simulated clock, and uses the real model with stubbed CMS, email, fax, voice, e-sign and payments, and a mock provider portal.

`s2p` drives that portal in a real browser. It finds Google Chrome by itself; for Edge or Brave, set `CHROME_PATH` in `.env` to the browser's `.exe`. Without a browser, `s2p` prints `SKIP` and the other scenarios still run.

## What a run prints

A timeline in simulated time (every wake, send, call, staff reply and upload), then one line per check: `PASS`, `FAIL` (a hard expectation or one of six global invariants failed) or `WARN` (a soft expectation missed). The exit code is 0 when every hard line passes. [runs/known-good.log](runs/known-good.log) is a full run of the first four from a fresh clone.

| Scenario | Firm | What happens |
|---|---|---|
| `s1` | A | The request needs approval; the app restarts mid-pause; staff approve with an edit while extending the treatment dates in the CMS; a call gets a quoted date; the records arrive and are uploaded |
| `s2` | A | The provider asks for a $25 prepayment, which staff approve; a wrong-patient PDF is refused with an alert; the agent follows up; the right PDF arrives twice and is stored once |
| `s2p` | A | The provider takes requests on its portal: staff approve the submission, a browser sub-agent submits it, later checks find it received and then ready and release the records, which arrive by email and are uploaded |
| `s3` | B | The HIPAA release is missing, so the agent asks the firm; the provider rejects the request and sends its own form; the client e-signs it; the request goes again with the signed form |
| `s5` | A | A fax-only provider never answers or replies; the task ends `blocked` at the 30-day cap |

A real run makes 10 to 17 model calls per scenario, at a few cents to under $0.20.

## Tracing and cost (optional)

```
PHOENIX_HOST=127.0.0.1 uvx --from arize-phoenix phoenix serve     # UI at http://127.0.0.1:6006
```

Then set `PHOENIX_ENDPOINT=http://127.0.0.1:6006/v1/traces` in `.env` and run a scenario. Each wake becomes one trace (its id is printed on the run's `wake_finished` lines) and each task one session, so Phoenix shows the cost of every model call, wake and task, cache reads and writes included. A traced real run of `s1` cost $0.087 over four wakes.

## Run the server

```
uv run uvicorn src.main:app
```

The worker runs inside the API process on the simulated clock, which moves when you `POST /clock/advance`. The stub CMS routes are under `/stub/cms`, inbound mail arrives at `POST /messages/inbound`, and `GET /tasks`, `GET /tasks/{id}/events` and `GET /tasks/{id}/thread` show the work.

## Repository map

| Path | What it holds |
|---|---|
| `src/` | The platform: `controllers` (HTTP), `services` (domain logic), `agents` (case agent, voice caller, reply classifier, prompts), `tools`, `middlewares`, `playbooks`, `clients` (database, clock, checkpointer, integrations), `worker.py` |
| `integrations/` | Contracts and stubs for the CMS, channels, voice, e-sign and payments, the mock provider portal, and the scripted stub world the scenarios run against |
| `skills/` | The medical records playbook skill and the sub-agent prompts |
| `seed/` | Firms, providers, clients, the scenarios and the fixture PDFs |
| `scripts/` | `demo.py` (the scenario runner), `check.py` (lint, types, complexity, line cap), `make_fixtures.py` |

`uv run python scripts/check.py` runs the import check, ruff, mypy (strict), the complexity check, the 200-line cap and a parse of every skill's frontmatter.
