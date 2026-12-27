# Steps so far

A record of what we did, in order, for someone who was not here. Times are IST.

## Where we are

**Done**

- Project plan and folder structure.
- uv, Python, all project libraries and Ollama installed on the Mac.
- The project has its own Git repository. Nothing is committed yet.
- The AI model `qwen3.5:4b` is downloaded and answers in the JSON shape we ask for.
- The network, the three agents, all three attacks, the dashboard and surprise checks are built.
- The demo, every attack and the surprise check have run with the real model. Results are in the [one-page report](ONE_PAGER.md).
- One command, `agentnet verify`, checks every point of the brief.

**Next**

- Make the first commit, record the demo and submit.

## Before the installation

1. **27 Dec 2026, about 10:50 PM.** Read the hackathon brief. The project folder was empty.
2. Wrote the plan, [PLAN.md](PLAN.md).
3. Created the repo structure: 46 files, made up of placeholder modules, a server with only a health check, the README, the licence and tests.
4. Ran it in a cloud workspace. All 4 starter tests passed on Python 3.13 and 3.11.
5. Copied it to the Mac.

## Installation on this Mac

27 Dec 2026, from about 11:00 PM. The Mac has Apple Silicon, 16 GB of memory and 785 GB of free disk space.

**Already there:** Git 2.54.0, Homebrew 7.0.19 and the system Python 3.9.6. We did not change any of them. uv and Ollama were missing.

### 1. Homebrew: failed, not used

```sh
brew install uv ollama
```

This failed with `/opt/homebrew is not writable`. Homebrew's folder belongs to a different account on this Mac. Homebrew suggested a `sudo chown` command. We did not run it, because it needs a password and would take Homebrew away from the other account. We used the official downloads instead.

### 2. uv 0.14.0: installed

```sh
curl -fsSL https://astral.sh/uv/install.sh -o install.sh
sh install.sh
```

We looked through the script before running it. It put `uv` and `uvx` in `~/.local/bin`. It also added one line to `~/.zshrc` and `~/.profile` so that new terminal windows can find them.

### 3. Project libraries: installed

```sh
uv sync --locked
```

uv downloaded its own Python 3.15.3, then installed 27 packages, including the project itself, into `.venv` in the project folder. Nothing went into the system Python. Main versions: FastAPI 0.169.0, Uvicorn 0.58.0, Pydantic 2.14.4, PyNaCl 1.6.2, HTTPX 0.29.0, pytest 9.2.0, Ruff 0.17.8.

### 4. Ollama 0.40.26: installed and running

```sh
curl -fL https://ollama.com/download/Ollama-darwin.zip -o Ollama-darwin.zip
mkdir x && ditto -xk Ollama-darwin.zip x
codesign --verify --deep --strict x/Ollama.app
spctl -a -vv x/Ollama.app
ditto x/Ollama.app /Applications/Ollama.app
mkdir -p ~/.local/bin ~/.ollama/logs
ln -s /Applications/Ollama.app/Contents/Resources/ollama ~/.local/bin/ollama
nohup ollama serve >> ~/.ollama/logs/server.log 2>&1 &
```

The two checks in the middle confirmed that the app is signed and that Apple has notarized it. No password was needed.

Ollama was started by hand, so it will not start again after a restart. Open the Ollama app or run `ollama serve` when you need it.

### 5. AI model: downloaded

```sh
ollama pull qwen3.5:4b
```

This took about 16 minutes, from 11:02 to 11:18 PM. The download is 4.0 GB. Our plan first said 3.3 GB, and we have corrected it. The Mac has enough memory, so we did not need the smaller `qwen3.5:2b`.

This model "thinks" before it answers unless told not to, so requests should send `"think": false`.

### 6. Git repository: created

```sh
git init -b main
```

A folder higher up was already a Git repository, so the project was being treated as part of it. The project now has its own repository on branch `main`. We did not touch the other one. There is no commit and no remote yet.

## Building the network

27 Dec 2026, from about 11:10 to 11:25 PM. We wrote the code in a cloud workspace, in the order of the plan, and tested it there. All 74 tests passed on Python 3.13 and on a test version of 3.15. Those runs used fixed replies, not the AI model. The tests cover each rule, all three attacks, and stopping an agent in the middle of a job. The README explains how to run everything.

## Testing with the real model

27 Dec 2026, from about 11:25 to 11:55 PM, on this Mac with `qwen3.5:4b`.

**What broke, and the fix**

| Problem | Fix |
| --- | --- |
| Runs hung for 5 minutes at a time. The model wrote `{` and then endless blank space, in 5 of 20 test requests | Ask for JSON on one line (0 of 20 after that), and limit the length of a reply |
| Planner planned three questions when asked for six | It states the number first, and a plan that does not match is rejected |
| A rejected draft could come back unchanged until Writer gave up | Every request uses a new seed |
| Questions asked for "girls in rupees", had 22.5 students, or were nearly all about buying gadgets | Writer rejects the first two, and each question gets its own setting and unit |
| Checker added two changes in a row instead of multiplying, so it was wrong in all 8 disputes over Writer's questions in one full set of runs | One line and an example in its prompt. In the next full set there were 2 disputes, and Checker was right to object both times |

The changes are in `src/agentnet/agents/`. No score weight, network check or attack was changed.

**Final runs, all with the finished code**

| Command | Time | Result |
| --- | --- | --- |
| `agentnet demo`, 3 runs | 22, 18 and 29 seconds | Six confirmed questions each time |
| `agentnet attack impersonation` | 26 seconds | All refused; Mimic 25 → 7 |
| `agentnet attack fake-reviews` | 1 second | Booster 25 → 25 |
| `agentnet attack bad-work` | 25 seconds | Slacker 62 → 43 |
| `agentnet attack bad-work --style poor` | 28 seconds | Slacker 62 → 43 |
| `agentnet attack bad-work --style subtle`, 3 runs | 16, 14 and 15 seconds | Caught by Checker each time; Slacker 62 → 62 |
| `agentnet surprise-check` | 18 seconds | Newcomer 25 → 33 → 40 → 45 → 45; Careless 25 → 11 |
| `uv run pytest` | 6 seconds | 78 passed, 1 warning |
| `uv run ruff check .` | | All checks passed |

The model starts from a fixed seed, so the second and third runs used a different one to get different questions.

## Checking against the brief, and a better dashboard

28 Dec 2026, from about 1:00 to 1:30 AM. We compared the code with the hackathon PDF. All five objectives and three attacks were covered, but some of the proof was hard to see.

| Gap | What we added |
| --- | --- |
| Nobody could see what an agent was doing right now | Agents report each step, and the dashboard and terminal show it live |
| Refused reviews and stopped agents that tried again were not in the log | Both are now logged |
| A score had no history | Each change is listed with its reason |
| Attack reports were only in the terminal | They are on the dashboard too |
| No single check of the whole brief | `agentnet verify` |

Trust weights, work checks and what the attackers do were not changed.

| Check | Result |
| --- | --- |
| `agentnet verify --llm scripted` | 11 of 11 passed, about 6 seconds |
| `agentnet verify` with `qwen3.5:4b` | 11 of 11 passed, 2 minutes 13 seconds |
| `uv run pytest` | 99 passed, 1 warning |
| `uv run ruff check .` | All checks passed |

We also looked at the dashboard in a browser: during a slow run, after every kind of attack, at phone width, with the keyboard, and after stopping everything.

## Check results after the installation

Run on this Mac on 27 Dec 2026, from 11:05 PM, before the network was built.

| Check | Result |
| --- | --- |
| `uv run pytest` | 4 passed, 1 warning |
| `uv run ruff check .` | All checks passed |
| `uv run agentnet serve`, then a request to `/health` | HTTP 200, `{"status":"ok"}`; server then stopped cleanly |
| One request to Ollama with a JSON schema | Reply matched the schema. 7.0 seconds for the first request, which includes loading the model, and 1.9 seconds for a repeat |

The warning says that Starlette's test client will stop supporting `httpx` and wants `httpx2`. It does not break anything today.

## Repeat this on another Mac

1. Install uv, then open a new terminal window:

   ```sh
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Install Ollama from [ollama.com](https://ollama.com/download) and open it.
3. In the project folder, install the libraries:

   ```sh
   uv sync --locked
   ```

4. Download the model. With 8 GB of memory or less, use `qwen3.5:2b` and set `AGENTNET_MODEL=qwen3.5:2b`.

   ```sh
   ollama pull qwen3.5:4b
   ```

5. Check it:

   ```sh
   uv run pytest
   uv run ruff check .
   uv run agentnet serve
   ```

   Then open <http://127.0.0.1:8000/health>. Press Ctrl+C to stop the server.

## Undo the installation

These commands delete things for good. Run only the parts you want.

- **Libraries.** In the project folder: `rm -rf .venv`
- **Model.** While Ollama is running: `ollama rm qwen3.5:4b`
- **Ollama.** Stop it with `pkill -x ollama`, or quit the app. Delete `/Applications/Ollama.app` and `~/.local/bin/ollama`. Then delete `~/.ollama`, which holds every downloaded model.
- **uv and its Python.** This also removes any Python that uv installed for other projects:

  ```sh
  uv cache clean
  rm -r "$(uv python dir)"
  rm ~/.local/bin/uv ~/.local/bin/uvx
  ```

  Then remove the line that mentions `.local/bin/env` from `~/.zshrc` and `~/.profile`.
- **Git repository.** Before the first commit, deleting the project's `.git` folder is harmless. After that it deletes the project's history.
