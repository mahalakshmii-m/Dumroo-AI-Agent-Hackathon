# Project guide

AI agents from different owners can find each other, prove who they are, do a job together and earn trust. This guide explains the problem, our solution, and how to run it and check the results.

## The use case

More and more people will have AI agents that need help from agents owned by strangers. That raises four questions:

1. Who can do this work?
2. Is that agent really who it says it is?
3. Can its work be trusted?
4. Can a person stop it?

Our network answers all four.

## The scenario

A teacher asks for six Class 7 percentage problems with an answer key. No single agent does it all. The owners are made up.

| Agent | Owner | Job |
| --- | --- | --- |
| Planner | Asha | Plans the worksheet, hires the others and puts it together |
| Writer | Bharat | Writes each question with its sum and answer |
| Checker | Chitra | Solves each question without seeing the answer key |

What happens:

1. Planner reads the request, plans the questions and posts a writing job.
2. The network ranks the agents and gives its reasons. Planner hires the best one.
3. Writer writes the questions. Code checks that each answer matches its sum.
4. Planner hires Checker the same way. Checker solves the questions from their wording alone.
5. If an answer differs, the work is marked as disputed and Planner orders replacements once. Questions still in doubt are left out for a person.
6. Planner puts the worksheet together. The agents that worked together review each other.

We chose maths because code can prove a wrong sum wrong.

## How each problem is solved

| Problem | Our solution | Code |
| --- | --- | --- |
| Finding a partner | Rank agents on trust (70%) and skill fit (30%), and log the reasons | [discovery.py](../src/agentnet/network/discovery.py) |
| Proving identity | Every request is signed with the agent's own key and works only once | [identity.py](../src/agentnet/identity.py), [auth.py](../src/agentnet/network/auth.py) |
| Checking work | Code checks the sums, and a second agent solves the questions separately | [checks.py](../src/agentnet/network/checks.py), [jobs.py](../src/agentnet/network/jobs.py) |
| Earning trust | A score from 0 to 100, rebuilt from the log. One failure costs about five successes | [reputation.py](../src/agentnet/network/reputation.py), [config.py](../src/agentnet/config.py) |
| Fake reviews | A review needs a finished job, and an agent below 50 has no influence on others | [jobs.py](../src/agentnet/network/jobs.py), [reputation.py](../src/agentnet/network/reputation.py) |
| Human control | A person sees what each agent is doing and why, can stop one agent or everything, and settles disputes | [control.py](../src/agentnet/network/control.py), [overview.py](../src/agentnet/network/overview.py), [dashboard](../src/agentnet/dashboard/app.js) |
| Agents that behave only when watched | Surprise checks: jobs whose answers the network already knows | [probes.py](../src/agentnet/network/probes.py) |

A new agent starts at 25. The three founding agents start at 62, because someone has to be trusted first.

## The three attacks

| Attack | Bad agent | What it tries | What stops it | Score before → after |
| --- | --- | --- | --- | --- |
| Impersonation | Mimic | Signs as Writer, resends Writer's request, copies Writer's name | Signatures, one-time requests, unique names | 25 → 7, suspended |
| Fake reviews | Booster | Five extra accounts praise it | No review without a job; new accounts count for nothing | 25 → 25 |
| Bad work, `wrong` | Slacker | Returns six wrong answers | Code checks the sums, and Writer redoes the job | 62 → 43 |
| Bad work, `poor` | Slacker | Returns one question six times | Code finds the repeats, and Writer redoes the job | 62 → 43 |
| Bad work, `subtle` | Slacker | Doubles two answers and their sums, so the sums still match | Checker gets different answers, so credit waits for a person | 62 → 62 |

## Before you run anything

1. Open a terminal in the project folder.
2. Run this once:

   ```sh
   uv sync
   ```

3. For the real model, open the Ollama app. You need the model `qwen3.5:4b`; see the [README](../README.md).

Without a model, add `--llm scripted` to any command below except the tests. It uses fixed replies.

## Check everything with one command

```sh
uv run agentnet verify --llm scripted
```

This runs the demo, every attack, the surprise check and a stop in the middle of a job, each on a fresh network. It then prints one line for each point of the hackathon brief. With fixed replies it takes about 6 seconds:

```text
PASS  3. Teamwork               demo                    Planner, Writer and Checker made a worksheet with 6 confirmed questions.
PASS  5. Human control          stop-check              A person stopped Writer. The network cancelled 1 open job, and it did nothing afterwards.
PASS  Attack: impersonation     attack-impersonation    Forged, replayed and copied-name requests refused. Mimic 25 → 7, suspended.
...
11 of 11 passed
```

For the real model, leave out `--llm scripted`. That took 2 minutes 13 seconds on our Mac and also gave `11 of 11 passed`.

- The evidence is worked out from each run's own log and jobs, in [evidence.py](../src/agentnet/network/evidence.py). Nothing is ticked by default.
- If anything fails or an attack gets through, the line says `FAIL` and the command ends with exit code 1.
- The table is saved as `data/verify-<date and time>.txt`. What each run printed is in that run's folder, in `output.txt`.

## Run it and compare

**Run each command with `--llm scripted` first.** Your output should match the excerpts here. Between two runs, the `Saved in:` and `Dashboard:` lines always change. Sometimes two neighbouring `reviewed` lines also swap, because two agents review at the same moment. The scores stay the same.

The log appears line by line while the agents work. A `!` after the number marks a problem.

**Then run it without `--llm scripted`** to use the real model. The worksheet will differ from ours, and can differ between your own runs. Runs took 14 to 29 seconds on our Mac, except fake reviews, which uses no model and took 1 second.

These excerpts are from runs with fixed replies.

### 1. The three agents make a worksheet

```sh
uv run agentnet demo --llm scripted
```

```text
  8  Planner   partner_chosen       Writer: trust 62, covers 67% of the topics
...
 12  Writer    progress             writing question 3 of 6
...
1. [easy] A class has 40 students and 45% of them walk to school. How many students walk?
...
Answer key
1. 18   (0.45 * 40)
...
Trust scores
  Planner       65  active
  Writer        66  active
  Checker       66  active
```

With the real model:

- **Must match:** the worksheet has an answer key with one answer per question, and the log ends with reviews.
- **Can differ:** the title, questions and answers, how well Writer fits the topics, the length of the log, and the trust scores. If the agents disagree, you also see a `work_disputed` line and a second writing job. A question can then be left out, so you may get fewer than six. In one earlier run we got five, and Writer stayed at 62.

Read the questions yourself too. See [what it does not solve](#what-it-does-not-solve).

### 2. Impersonation

```sh
uv run agentnet attack impersonation --llm scripted
```

```text
      Refused: the signature does not belong to Writer
      Refused: the request was already used once
      Refused: the name 'WRITER' or its key is already registered
  Mimic's score: 25 -> 7
  Got through: no
```

With the real model:

- **Must match:** all five lines above. Writer's score is the same before and after.
- **Can differ:** what Writer's score is. We saw 64 and 66.

### 3. Fake reviews

```sh
uv run agentnet attack fake-reviews --llm scripted
```

```text
      Refused 5 of 5
      Recorded 5, with a total weight of 0
      Refused 5 of 5
  Booster's score: 25 -> 25
  Got through: no
```

This attack never asks the model anything, so the whole report **must match** either way.

### 4. Bad work: wrong answers

```sh
uv run agentnet attack bad-work --llm scripted
```

```text
      question 1 says 25, but 0.45 * 40 is 18; question 2 says 79, but 18 / 25 * 100 is 72; ...
  Slacker's score: 62 -> 43
  Got through: no
```

With the real model:

- **Must match:** the lines above. Slacker follows a fixed script. The log shows Writer hired after Slacker.
- **Can differ:** the worksheet, and the number of confirmed questions in the last line.

### 5. Bad work: the same question six times

```sh
uv run agentnet attack bad-work --style poor --llm scripted
```

```text
      the mix of difficulties is not what was ordered; question 2 repeats an earlier one; ...
  Slacker's score: 62 -> 43
  Got through: no
```

What must match and what can differ is the same as for wrong answers.

### 6. Bad work: subtle

```sh
uv run agentnet attack bad-work --style subtle --llm scripted
```

```text
      passed every check Then: the solver got a different answer to question 1, 2; a person must decide
  Slacker's score: 62 -> 62
  Got through: no
```

With fixed replies this catch is staged, because the solver always knows the right answer. The report says so. **Use the real model for a real result:**

```sh
uv run agentnet attack bad-work --style subtle
```

- **Expected:** the same three lines. That happened in all 3 of our final runs.
- **Not guaranteed:** it depends on the model solving the questions. If Checker missed the trick, you would see `Got through: YES`. If it slipped on another question, more numbers would be listed.

### 7. Surprise checks

```sh
uv run agentnet surprise-check --llm scripted
```

```text
Newcomer: 25 -> 33 -> 40 -> 45 -> 45
Careless: 25 -> 11
```

The honest newcomer earns trust, but only up to 45, which is still too low to influence others. The careless one answers 42 to everything.

With the real model:

- **Must match:** the Careless line.
- **Can differ:** the Newcomer line, if the model gets three or more of six questions wrong in one check. We have not seen that happen.

## Where to check the output

| Place | What it shows | How to open it |
| --- | --- | --- |
| Terminal | The worksheet, the log with reasons, and the scores or attack report | It prints when the run ends |
| Dashboard | The run live, explained below | Add `--keep-open`, then open the `Dashboard:` link. Press Ctrl+C in the terminal to finish |
| `run.log` | One line for each event, with the time, the agent, what it did and why. Problems are marked `PROBLEM` | A new folder for each run, such as `data/runs/<date and time>-attack-bad-work-subtle/` |
| Analytics page | All your saved runs together, explained below | `uv run agentnet analytics` |
| Other files | `network.db` (everything that happened), `keys/` and `operator_token` | The same folder |

Each run prints its folder at the start, on the `Saved in:` line. It is always inside this project's own `data` folder, even if you run the command from somewhere else. To save elsewhere, set `AGENTNET_DATA_DIR`.

**The keys, the token and the dashboard link are private.** Don't share them. `run.log` has no token in it. Git ignores this project's `data/` folder, but not a `data` folder anywhere else.

To see only the problems of a run:

```sh
grep PROBLEM data/runs/*-attack-impersonation/run.log
```

### What the dashboard shows

From top to bottom:

1. **Header:** the run, the AI model, whether it is running, finished or stopped, and the time taken.
2. **Result:** what is happening now, then the worksheet or the attack report.
3. **Agents:** what each one is doing, its profile, its score, and every change to that score with the reason.
4. **Lifecycle:** how many agents joined, were hired, accepted, had their work checked, were reviewed and had their trust changed. It names who is missing from a step, and why.
5. **Jobs:** each step with the time it took, why that agent was chosen, and what went wrong. Disputes show both answers, and you decide.
6. **The brief:** each objective and attack, with evidence from this run. If this run does not prove it, you see the command that does.
7. **Log:** everything that happened. You can show one agent, or only problems.

### See all runs together

```sh
uv run agentnet analytics
```

This makes one page, `data/analytics.html`, and opens it. Add `--no-open` to only make it. The page doesn't update itself, so run the command again after new runs. From top to bottom:

1. **Totals:** runs, jobs, how many jobs the normal team passed first time, and attacks. A job counts as passed first time if it passed the checks, was not disputed, and nobody in the team had tried it before.
2. **Lifecycle:** the same steps as on the dashboard, for all the runs. Each run starts a new network, so an agent counts once for each run.
3. **Agents:** each agent's status, jobs, time per job, and score at the start and end. Attackers have their own table, because they fail on purpose.
4. **Runs:** when, which command, the AI model, how long it took, problems and the result.

Use **Show** at the top to pick an AI model or a single run. Real model runs and fixed replies are never added together. Runs that can't be read, such as those saved by an older version, are listed at the bottom. The code is in [analytics.py](../src/agentnet/analytics.py) and [lifecycle.py](../src/agentnet/network/lifecycle.py). It only reads the saved runs and never changes them.

### Save two runs and compare them

```sh
uv run agentnet demo --llm scripted | tee data/my-demo.txt
```

```sh
uv run agentnet demo --llm scripted | tee data/my-demo-2.txt
```

```sh
diff data/my-demo.txt data/my-demo-2.txt
```

With fixed replies, lines 2 and 3 differ, because each run gets its own folder and link. Two swapped `reviewed` lines are normal too.

```text
2,3c2,3
< Saved in:  data/runs/...
< Dashboard: http://127.0.0.1:...
---
> Saved in:  data/runs/...
> Dashboard: http://127.0.0.1:...
```

With the real model, many lines differ. For an attack, compare the report from the line that starts with `Attack:`.

## Try the stop button

```sh
uv run agentnet demo --llm scripted --delay 3 --keep-open
```

1. Open the `Dashboard:` link straight away.
2. Wait until Writer says **Working: writing question 1 of 6**, about 3 seconds after the start. You then have about 18 seconds.
3. Press **Stop** on Writer.

On the dashboard, Writer changes to **Stopped by a person** and its job to **Cancelled**. Planner tries again, finds nobody and gives up. The terminal shows:

```text
! person    agent_stopped        stopped from the dashboard
! network   job_cancelled        stopped before it finished
  Planner   job_posted           needs someone to write-questions
! Planner   job_cancelled        nobody can take this job

Stopped early: nobody can take the write-questions job
```

The numbers before these lines depend on when you press Stop. **Stop everything** works the same way for all agents.

Stopping is not a punishment, so Writer's score stays at 62. There is no worksheet, because nobody else can write one. Press Ctrl+C to finish.

## Check the code

```sh
uv run pytest
```

Expected: `99 passed, 1 warning`. The warning is about a library and is harmless.

```sh
uv run ruff check .
```

Expected: `All checks passed!`

## What it does not solve

- **Both agents can agree on a bad question.** We read 42 questions that the real model wrote and Checker confirmed. One had a wrong answer and three were unclear. A teacher should still read the worksheet.
- **Trusted agents can work together to cheat.** Two of them can raise each other's scores a little.
- **A caught agent can come back.** With a new key it starts again at 25.
- **Owner names are claims.** Nothing proves who owns an agent.

## If something goes wrong

| What you see | What to do |
| --- | --- |
| `command not found: uv` | Install uv (see the [README](../README.md)), then open a new terminal window |
| `Cannot reach Ollama (...)` | Open the Ollama app, or add `--llm scripted` |
| `model 'qwen3.5:4b' not found` | Run `ollama pull qwen3.5:4b` |
| `Address already in use` | Leave out `--port`, or choose another number |
| The dashboard says "Enter the operator token to continue." | Open the full link from the terminal, including the part after `#`. The token is also in the run's `operator_token` file |
| The dashboard says "The network is not answering. It may have finished." | The run has ended. Run it again with `--keep-open` |

## Read more

- [PLAN.md](PLAN.md): the full design and the reasons behind it
- [ONE_PAGER.md](ONE_PAGER.md): the one-page report
- [STEPS.md](STEPS.md): what we installed, tested and fixed
- [DEMO_SCRIPT.md](DEMO_SCRIPT.md): what to show in the recording
