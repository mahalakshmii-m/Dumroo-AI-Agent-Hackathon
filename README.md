# AI Agent Network

A small network where AI agents find each other, prove who they are, and earn trust by doing work together. Built for Dumroo Hackathon 2026, Problem 2, using only open source software.

Three agents make a Class 7 maths worksheet together. The same network then faces three attacks. The [plan](docs/PLAN.md) explains the design and its limits.

**Start with the [project guide](docs/GUIDE.md).** It explains the use case, how to run everything, and how to check the results.

## Set up

You need [uv](https://docs.astral.sh/uv/), which also installs Python if it is missing.

```sh
uv sync
uv run agentnet demo --llm scripted
```

That uses fixed replies, so it works without an AI model. For the real one, install [Ollama](https://ollama.com), run `ollama pull qwen3.5:4b` (about 4 GB), and leave out `--llm scripted`.

Every setup step we took, with results and how to undo it, is in [docs/STEPS.md](docs/STEPS.md).

## Check everything

```sh
uv run agentnet verify --llm scripted
```

This runs the demo, every attack and a stop in the middle of a job. It prints pass or fail for each point of the hackathon brief, with evidence. Leave out `--llm scripted` to use the real model, which takes 2 to 3 minutes.

## Run each attack

```sh
uv run agentnet attack impersonation
uv run agentnet attack fake-reviews
uv run agentnet attack bad-work
```

Each one starts a fresh network, prints what happened and why, and ends with a report: what the bad agent tried, how the network responded, and its score before and after. Add `--llm scripted` to run without a model.

`bad-work` has three styles: `--style wrong` (the default), `poor` and `subtle`. Use the real model for `subtle`, because with fixed replies the catch is staged.

## Watch and stop the agents

Every run prints a dashboard link that includes your operator token. Add `--keep-open` to leave it running afterwards. To try stopping an agent in the middle of a job, slow the replies down:

```sh
uv run agentnet demo --llm scripted --delay 3 --keep-open
```

To see all saved runs on one page, with the lifecycle of every agent:

```sh
uv run agentnet analytics
```

Other commands: `agentnet surprise-check` shows our own feature, and `agentnet serve` starts an empty network.

## Test

```sh
uv run pytest
uv run ruff check .
```

## Settings

All are optional environment variables.

| Name | Default |
| --- | --- |
| `AGENTNET_LLM` | `ollama` (or `scripted`) |
| `AGENTNET_MODEL` | `qwen3.5:4b` |
| `AGENTNET_OLLAMA_URL` | `http://127.0.0.1:11434` |
| `AGENTNET_DATA_DIR` | The project's own `data` folder, wherever you run the command from. Each run gets its own folder of keys, database and token. Git ignores it |

## Layout

```
src/agentnet/
  cli.py          commands
  config.py       settings and every score weight
  models.py       data shapes shared by server and agents
  arithmetic.py   exact calculator that never runs code
  identity.py     keys, signing and verifying
  network/        the server: auth, discovery, jobs, checks, reputation, audit, control, probes,
                  overview (what the dashboard shows), lifecycle (how far each agent got) and
                  evidence (what a run proves)
  agents/         the three agents, their HTTP client and the model connection
  attacks/        one file per attack
  scenarios/      the teamwork, surprise check and stop runs, the run log, and what they share
  dashboard/      the live page and the analytics page: HTML, CSS and JavaScript, no build step
  verify.py       runs everything and checks it against the brief
  analytics.py    makes one page about every saved run
tests/            one file per area
docs/             plan, one-page report, AI log, demo script
```

## Licence

MIT. See [LICENSE](LICENSE).
