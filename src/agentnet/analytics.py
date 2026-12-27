"""One page about every saved run: totals, the agents' lifecycle, each agent and each run.

Everything is worked out from the runs' own databases, which are opened read-only.
"""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median, median_low

from agentnet.network import lifecycle, overview
from agentnet.network.evidence import FAILED
from agentnet.network.lifecycle import ATTACKERS, OTHERS, TEAM
from agentnet.network.store import Store

DASHBOARD = Path(__file__).parent / "dashboard"
FIXED_REPLIES = "fixed replies"  # How the name of the model starts when there is no model.


def write_page(data_dir: Path) -> tuple[Path, int, int]:
    """Write the page, and return its path and how many runs were read and skipped."""
    states, skipped = load(data_dir)
    # Escaping "<" keeps text from an agent from ending the script tag that holds the data.
    data = json.dumps(collect(states, skipped)).replace("<", "\\u003c")
    page = (DASHBOARD / "analytics.html").read_text(encoding="utf-8")
    for file in ("style.css", "shared.js"):
        page = page.replace(f"[[{file}]]", (DASHBOARD / file).read_text(encoding="utf-8"))
    path = data_dir / "analytics.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page.replace("[[data]]", data), encoding="utf-8")
    return path, len(states), len(skipped)


def load(data_dir: Path) -> tuple[dict[str, dict], list[dict]]:
    """Read every saved run, newest first. Skip a run that cannot be read, and say why."""
    states, skipped = {}, []
    for path in sorted(data_dir.glob("runs/*/network.db"), reverse=True):
        name = path.parent.name
        try:
            store = Store(path, read_only=True)
            try:
                state = overview.build(store)
            finally:
                store.close()
        except Exception as error:  # One damaged file must not hide all the other runs.
            is_old = "no such table: run" in str(error)
            why = "saved by an older version" if is_old else f"damaged ({type(error).__name__})"
            skipped.append({"run": name, "reason": why})
            continue
        if state["run"]:
            states[name] = state
        else:
            skipped.append({"run": name, "reason": "it does not say which AI model it used"})
    return states, skipped


def collect(states: dict[str, dict], skipped: list[dict]) -> dict:
    """Summarise the runs of each AI model, and each run alone, but never mix two models."""
    models = {state["run"]["model"] for state in states.values()}
    views = []
    for model in sorted(models, key=lambda name: (name.startswith(FIXED_REPLIES), name)):
        chosen = [name for name, state in states.items() if state["run"]["model"] == model]
        views.append({"label": model, "is_group": True, "runs": chosen})
    views += [{"label": name, "is_group": False, "runs": [name]} for name in states]
    for view in views:
        chosen = [states[name] for name in view["runs"]]
        view["totals"] = totals(chosen)
        view["lifecycle"] = lifecycle.collect(chosen)
        view["agents"] = agent_rows(chosen)
    return {
        "made": f"{datetime.now():%d %b %Y, %H:%M}",
        "views": views,
        "runs": {name: run_row(state) for name, state in states.items()},
        "skipped": skipped,
    }


def totals(states: list[dict]) -> dict:
    jobs, first_tries = Counter(), Counter()
    for state in states:
        roles = {agent["agent_id"]: lifecycle.role(agent, state) for agent in state["agents"]}
        for job in state["jobs"]:
            if job["is_probe"]:
                jobs["surprise checks"] += 1
                continue
            worker = roles.get(job["worker_id"], "nobody hired")
            jobs[worker] += 1
            if worker == TEAM and _is_first_try(job, state["jobs"], roles):
                first_tries[_first_result(job, state["log"])] += 1
    attacks = [state for state in states if state["run"]["name"].startswith("attack-")]
    return {
        "runs": len(states),
        "jobs": jobs,
        "first_tries": first_tries,
        "attacks": len(attacks),
        "attacks_through": sum(_got_through(state) for state in attacks),
        "attacks_unfinished": sum(not state["run"]["report"] for state in attacks),
    }


def _is_first_try(job: dict, jobs: list[dict], roles: dict[str, str]) -> bool:
    """Whether no team member did this work before. Redoing an attacker's job still counts."""
    while job["retry_of"]:
        job = next(earlier for earlier in jobs if earlier["job_id"] == job["retry_of"])
        if roles.get(job["worker_id"]) == TEAM:
            return False
    return True


def _first_result(job: dict, log: list[dict]) -> str:
    """What happened before any person decided: passed, failed, disputed or no result."""
    actions = [entry for entry in log if entry["details"].get("job_id") == job["job_id"]]
    checked = [entry for entry in actions if entry["action"] == "work_checked"]
    if not checked:
        return "no result"
    if any(entry["action"] == "work_disputed" for entry in actions):
        return "disputed"
    return "passed" if checked[0]["details"]["passed"] else "failed"


def _got_through(state: dict) -> bool:
    """Trust the evidence in the log, not only the attack's own report."""
    return any(p["title"].startswith("Attack") and p["status"] == FAILED for p in state["brief"])


def agent_rows(states: list[dict]) -> list[dict]:
    """One row for each name and role, over all the given runs."""
    found: dict[tuple[str, str], list[tuple[dict, dict]]] = {}
    for state in states:
        for agent in state["agents"]:
            key = (lifecycle.role(agent, state), agent["name"])
            found.setdefault(key, []).append((agent, state))
    order = [TEAM, ATTACKERS, OTHERS]
    keys = sorted(found, key=lambda key: order.index(key[0]))
    return [{"role": key[0], "name": key[1]} | _agent_row(found[key]) for key in keys]


def _agent_row(found: list[tuple[dict, dict]]) -> dict:
    jobs, checks, times = Counter(), Counter(), []
    for agent, state in found:
        for job in state["jobs"]:
            if job["worker_id"] == agent["agent_id"]:
                (checks if job["is_probe"] else jobs)[job["status"]] += 1
                times += _seconds_taken(job, state["log"])
    ends = [agent["score"] for agent, _ in found]
    return {
        "runs": len(found),
        "statuses": Counter(lifecycle.final_status(agent, state) for agent, state in found),
        "jobs": jobs,
        "surprise_checks": checks,
        "seconds": median(times) if times else None,
        "timed_jobs": len(times),
        "start": median_low(lifecycle.starting_score(agent) for agent, _ in found),
        "end": median_low(ends),
        "end_range": [min(ends), max(ends)],
    }


def _seconds_taken(job: dict, log: list[dict]) -> list[float]:
    """The time from accepting a job to its check, or nothing if it never got that far."""
    at = {e["action"]: e["time"] for e in log if e["details"].get("job_id") == job["job_id"]}
    checked = at.get("work_checked") or at.get("probe_checked")
    return [_seconds(at["job_accepted"], checked)] if checked else []


def run_row(state: dict) -> dict:
    run = state["run"]
    start = datetime.fromisoformat(run["started_at"]).astimezone()
    return {
        "when": f"{start:%d %b, %H:%M:%S}",
        "command": run["name"],
        "model": run["model"],
        "result": _result(state),
        "seconds": _seconds(run["started_at"], run["finished_at"]) if run["finished_at"] else None,
        "problems": sum(entry["is_problem"] for entry in state["log"]),
        "changed_entry": state["broken_log_entry"],
    }


def _result(state: dict) -> list[str]:
    """Return what came out of a run in words, and whether that is good, bad or a warning."""
    run, actions = state["run"], {entry["action"] for entry in state["log"]}
    if _got_through(state):
        return ["The attack got through", "bad"]
    if run["report"]:
        return ["The attack did not get through", "good"]
    if actions & {"agent_stopped", "network_stopped"}:
        return ["Stopped by a person", "warn"]
    if run["status"] != "finished":
        return ["Stopped early" if run["finished_at"] else "Not finished", "bad"]
    if run["worksheet"]:
        count, left_out = (len(run["worksheet"][key]) for key in ("questions", "needs_person"))
        text = f"Worksheet with {count} question{'' if count == 1 else 's'}"
        return [f"{text}, {left_out} left for a person", "warn"] if left_out else [text, "good"]
    return ["Finished", "good"]


def _seconds(start: str, end: str) -> float:
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
