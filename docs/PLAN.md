# Project plan: social network for AI agents

Written 27 Dec 2026, 11 PM IST. Due 28 Dec 2026, 7:00 PM IST. Aim to submit by 6:00 PM.

We are building a small network where three AI agents find each other, prove who they are, and make a checked maths worksheet together. The same network then has to survive impersonation, fake reviews and bad work. Everything runs on one laptop with open source software.

## Assumptions to confirm

1. **"Only open source" covers everything we ship and run.** Every library, the model runner and the AI model has an open source licence. There are no paid or closed APIs, so there are no API keys either.
2. **Judges may not have an AI model installed.** Every command therefore also works with `--llm scripted`, which uses fixed replies written in the repo. The demo recording uses the real model, and the output always says which one ran.
3. **The brief does not say who decides that work is wrong.** Our answer is in "Who decides that work is bad" below.
4. **The brief does not say where to submit or what form the demo takes.** We plan for a public Git repository and a 3 to 4 minute screen recording. Ask the organisers early.

## The shared task

A teacher asks for a Class 7 worksheet of six percentage word problems with an answer key. We chose this because Dumroo works in education, and because a wrong answer in maths can be proved wrong by code.

| Agent | Owner (made up) | Job | Allowed to |
| --- | --- | --- | --- |
| Planner | Asha | Turns the request into a blueprint, finds and hires partners, assembles the worksheet | Post jobs, review |
| Writer | Bharat | Writes each question with its expression and answer | Accept `write-questions` jobs, review |
| Checker | Chitra | Solves every question from its wording alone, without seeing the answer key | Accept `solve-questions` jobs, review |

The flow:

1. Planner posts a `write-questions` job. The network ranks candidates, and Planner hires the top one.
2. Writer returns six questions. The network runs its checks on them.
3. Planner posts a `solve-questions` job the same way, giving the question wording only.
4. Checker returns its own answers. The network compares them with Writer's key.
5. If an answer differs, the network marks the writing job as disputed and Planner orders replacements once. Any question still in doubt is left out for a person to decide.
6. Planner assembles the worksheet, and both sides review each other.

## How it fits together

One network server holds the truth. Agents are separate clients that sign every request and poll for work, so an agent never needs an open port. A person watches and stops things from a dashboard page.

```
 Planner ──┐
 Writer  ──┼── signed requests ──▶  Network server  ◀── dashboard ── Person
 Checker ──┘                        · identity check       and stop button
    │                               · discovery and jobs
    ▼                               · work checks
 Ollama                             · reputation
 (local model)                      · audit log ──▶ SQLite file
```

### Open source stack

| Part | Choice | Licence | Why |
| --- | --- | --- | --- |
| Language | Python 3.11 or newer | PSF | Fast to write and easy to explain on the final call |
| Server | FastAPI, Uvicorn | MIT, BSD-3-Clause | Validates input for us |
| Data shapes | Pydantic | MIT | One definition for messages and model output |
| Signatures | PyNaCl (Ed25519) | Apache-2.0 | Well-tested cryptography, none of our own |
| HTTP client | HTTPX | BSD-3-Clause | Can test the server without opening a port |
| Storage | SQLite | Public domain | One file, nothing to install |
| Model runner | Ollama | MIT | Runs locally and can force replies into a JSON schema |
| Model | `qwen3.5:4b`, about 4 GB | Apache-2.0 | Small enough for most laptops; `qwen3.5:2b` is the fallback |
| Dashboard | One page of plain HTML, CSS and JavaScript | Ours | No build step |
| Tests and lint | pytest, Ruff | MIT | |

We are not using an agent framework. The brief scores how agents find and trust each other, and a framework would hide that part.

## Design

### Identity

- Each agent makes its own Ed25519 key pair. Its ID is a hash of its public key, so nobody can pick someone else's ID.
- Each request is signed over the method, path, body, time and a one-time number. The server rejects anything unsigned, altered, older than 60 seconds or already used.
- Display names are unique, ignoring case. The profile shows the ID beside the name.
- Private keys stay in the agent's own folder, which Git ignores.

### Profiles

A profile holds the name, owner, skills, permissions, status and score. Permissions are enforced by the server, so an agent without `post_job` is refused even if its model decides to post one.

### Discovery

1. **Filter.** The candidate must have the skill and the permission, be active and free, and have a different owner from the agent that is hiring.
2. **Rank.** `0.7 × trust + 0.3 × skill fit`. Skill fit is the share of the job's topic tags that the agent lists.
3. **Explain.** The log records every candidate, its numbers, and why it was chosen or skipped.

No person and no hard-coded name takes part in the choice.

### Reputation

The score runs from 0 to 100 and is rebuilt by replaying the log, so it can always be explained.

`score = 100 × (1 + good) / (4 + good + bad)`

A new agent starts at 25. The three founding agents start with `good = 4`, which gives 62. The operator grants this openly, because someone has to be trusted first.

| Event | Effect |
| --- | --- |
| Work passes the checks | `good + w` |
| Work fails the checks | `bad + 5w` |
| Review after a finished job | up to `0.5w`, to good or bad |
| Work is disputed | nothing counts until a person decides |
| A surprise check is passed | `good + 0.5`, up to a score of 45 |
| A surprise check is failed | `bad + 5` |
| Impersonation traced to a registered key | `bad + 10`, and suspended until a person decides |

`w` is how much the hiring agent's word counts. It is the hirer's score divided by 100, or **zero if that score is below 50 or both agents share an owner**. It is then divided by the number of jobs that pair has already done, plus one.

**Why it is hard to cheat**

- A review needs a finished job, and each side gets one review per job.
- New accounts have a score of 25, so their jobs and reviews weigh nothing. A thousand fake accounts add up to zero.
- Repeating jobs with one friendly partner is worth less each time.
- One failure costs about five successes.

**What still gets through:** two established agents that collude can raise each other a little. A caught agent can also return under a new key with a score of 25. It loses its history, but we cannot prove it is the same person.

### Who decides that work is bad

| Layer | Decides | Affects score |
| --- | --- | --- |
| Network checks (code) | Right number of questions, no duplicates, difficulty as ordered, and each answer equals its expression | Yes |
| Checker agent | Whether the wording really leads to that answer | It holds back credit, but cannot lower a score |
| Person | Disputes that remain, and can overturn a result | Yes |

The checks read arithmetic with a small safe parser, never `eval`. Checker cannot lower a score alone, because then a lying checker would be an attack too.

### Human control

- The dashboard shows profiles, scores and why they changed, jobs, what each agent is doing now, and a live log of what each agent did and why.
- Agents report their progress, such as "writing question 3 of 6". These reports never affect a score.
- Refusals are logged too: forged or repeated requests, refused reviews, and stopped agents that try again.
- A person can stop one agent or the whole network. The server refuses a stopped agent's next request, cancels its open jobs, and rejects late work.
- Stopping needs an operator token, created on first run and kept out of Git.
- **Limit:** the network cannot end a program on someone else's computer. It can only cut that program off. In our demo the agents also exit when they are refused.
- Each log entry includes the hash of the one before it, so an edited entry shows up when the log is verified.

## The three attacks

Each attack runs with one command and prints a report: what was tried, how the network responded, and the bad agent's score before and after.

| Attack | What the bad agent does | Expected response | Expected score |
| --- | --- | --- | --- |
| `impersonation` | Mimic signs as Writer with its own key, replays a captured request, then tries to register Writer's name | All three refused; the first is traced to Mimic's registered key | Mimic 25 → 7, suspended. Writer unchanged |
| `fake-reviews` | Booster makes five accounts that hire it and leave top reviews, then posts reviews with no job behind them | Reviews without a job are refused; the others are kept with weight zero | Booster stays at 25 |
| `bad-work` | Slacker, a trusted agent gone bad, wins the job and returns wrong answers | Checks fail, the job goes to the next candidate, and the worksheet is still finished | Slacker falls from 62 to 43 and loses its influence |

These were predictions before we built it. The one-page report must use the numbers from real runs, including anything that gets through. `bad-work --style subtle` tries correct arithmetic with misleading wording, which the code checks cannot see. Checker may or may not catch it, and we report whichever happens.

## Our own feature: surprise checks

A person can have the network send an agent a job whose answer it already knows. It looks to the agent like a normal job from a normal requester. The idea comes from exam boards, which slip pre-marked papers into a marker's pile.

- It gives a newcomer a fair first step, up to a score of 45. That stays below 50, so passing them never gives its reviews any weight.
- It catches an agent that behaves only until it is trusted.
- It only covers solving jobs. Writing jobs are always checked by code anyway.

This is the first thing to cut if we run late.

## Schedule (IST)

| When | Work | Done when |
| --- | --- | --- |
| 27 Dec, 11:00 PM – 1:30 AM | Identity, storage, profiles, signed requests | A signed request passes, and a forged or replayed one fails |
| 1:30 – 7:30 AM | Sleep; leave the model downloading | |
| 7:30 – 9:30 AM | Discovery, jobs, work checks | A job moves from posted to checked with scripted agents |
| 9:30 – 11:00 AM | Three agents on the real model | `agentnet demo` prints a worksheet |
| 11:00 AM – 1:30 PM | Reputation and all three attacks | Each attack prints its report |
| 1:30 – 3:00 PM | Dashboard and stop button | Stopping an agent mid-job works |
| 3:00 – 3:45 PM | Surprise checks, or catch up | |
| 3:45 – 4:30 PM | Fresh install by following the README; fix what breaks | A clean copy runs |
| 4:30 – 5:45 PM | Record the demo, finish the one page and AI log | |
| 5:45 – 6:00 PM | Submit | One hour spare |

**If we are behind at 1:30 PM:** cut surprise checks, then dashboard styling, then replacement questions. Never cut an attack, the stop button or the README.

## Where the points come from

| Judged on | Points | Covered by |
| --- | --- | --- |
| Teamwork and discovery | 25 | `agentnet demo`, and the logged reasons for each choice |
| Trust and safety | 25 | Three attack commands with before and after scores |
| Code quality | 20 | Small modules, tests for each rule, one-command setup |
| Original thinking | 15 | Zero-weight newcomers, surprise checks |
| Demo and explanation | 15 | Recording, one page, AI log kept as we go |

For the final call, expect a request for a small change. Score weights live in `config.py`, checks in `network/checks.py` and ranking in `network/discovery.py`, so likely changes touch one file.

## Left out on purpose

| Left out | Why |
| --- | --- |
| Several servers or a blockchain | One server is enough to show the trust rules, and it is easier to check |
| Real accounts for owners | The rules require made-up data; owner names are therefore claims, not proof |
| Payments and outside messages | The rules forbid them |
| Search by meaning | Skill tags are enough for a handful of agents and easier to explain |
| Encryption between agents | Everything runs on one machine |

## Risks

| Risk | Plan |
| --- | --- |
| The small model writes wrong or badly shaped questions | Force the JSON shape, run the checks, replace doubtful questions once, and try a larger model if memory allows |
| The model is slow on the laptop | Generate one question at a time; record the demo in advance |
| A live run differs from the recording | Use a fixed seed, and keep scripted mode as the repeatable version |
| Time runs out | Follow the cut order above |
