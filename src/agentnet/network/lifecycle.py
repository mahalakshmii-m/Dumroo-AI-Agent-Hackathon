"""How far each agent got: joined, hired, accepted, checked, reviewed, trust changed.

It reads only what `overview.build` returns. The dashboard passes one run and the analytics page
passes many, so both always count in the same way.
"""

from collections import Counter

TEAM_NAMES = {"Planner", "Writer", "Checker"}  # The network refuses a second agent with a name.
TEAM, ATTACKERS, OTHERS = "Normal team", "Attackers", "Other agents"
STAGES = ["Joined", "Hired", "Accepted", "Work checked", "Reviewed", "Trust changed"]


def collect(states: list[dict]) -> list[dict]:
    """Count the agents that reached each stage, one group at a time."""
    members = [(role(agent, state), agent, state) for state in states for agent in state["agents"]]
    return [
        _count([(agent, state) for group, agent, state in members if group == wanted], wanted)
        for wanted in (TEAM, ATTACKERS, OTHERS)
        if any(group == wanted for group, _, _ in members)
    ]


def role(agent: dict, state: dict) -> str:
    """Keep attackers apart from the normal team, because their failures are intended."""
    if agent["name"] in TEAM_NAMES:
        return TEAM
    run = state["run"] or {}
    is_attack = run.get("report") or run.get("name", "").startswith("attack-")
    return ATTACKERS if is_attack else OTHERS


def final_status(agent: dict, state: dict) -> str:
    if agent["status"] == "active" and state["stopped"]:
        return "network stopped"
    return agent["status"]


def starting_score(agent: dict) -> int:
    """The score an agent was given, before it earned or lost any trust itself."""
    given = [change for change in agent["score_changes"] if not _is_earned(change)]
    return given[-1]["after"]


def _is_earned(change: dict) -> bool:
    return change["before"] is not None and change["action"] != "founder_named"


def _count(members: list[tuple[dict, dict]], group: str) -> dict:
    reached, missing, ended = Counter(), {stage: {} for stage in STAGES}, {}
    for agent, state in members:
        stages = _stages(agent, state)
        reached.update(stages)
        for before, stage in zip(STAGES, STAGES[1:], strict=False):
            if before in stages and stage not in stages:
                reason = _why_not(stage, agent, state)
                missing[stage].setdefault(reason, Counter())[agent["name"]] += 1
        status = final_status(agent, state)
        if status != "active":
            ended.setdefault(status, Counter())[agent["name"]] += 1
    return {
        "group": group,
        "total": len(members),
        "stages": [
            {"stage": stage, "reached": reached[stage], "missing": missing[stage]}
            for stage in STAGES
        ],
        "ended": ended,
    }


def _stages(agent: dict, state: dict) -> set[str]:
    own, log = agent["agent_id"], state["log"]
    tests = {
        "Joined": True,
        "Hired": any(job["worker_id"] == own for job in state["jobs"]),
        "Accepted": any(e["action"] == "job_accepted" and e["actor_id"] == own for e in log),
        "Work checked": any(
            e["action"] in {"work_checked", "probe_checked"} and e["details"]["worker_id"] == own
            for e in log
        ),
        "Reviewed": any(
            e["action"] == "reviewed" and e["details"]["subject_id"] == own for e in log
        ),
        "Trust changed": any(_is_earned(change) for change in agent["score_changes"]),
    }
    return {stage for stage, is_reached in tests.items() if is_reached}


def _why_not(stage: str, agent: dict, state: dict) -> str:
    jobs = [job for job in state["jobs"] if job["worker_id"] == agent["agent_id"]]
    if stage == "Hired" and "accept_job" not in agent["permissions"]:
        return "not allowed to take jobs"
    if stage in {"Hired", "Accepted", "Work checked"} and agent["status"] != "active":
        return f"{agent['status']} first"
    if stage == "Reviewed" and all(job["is_probe"] for job in jobs):
        return "surprise checks get no review"
    if stage in {"Accepted", "Work checked"} and jobs[-1]["status"] == "cancelled":
        return "the job was cancelled"
    return {
        "Hired": "never chosen",
        "Accepted": "has not answered the offer",
        "Work checked": "has not handed in work",
        "Reviewed": "nobody reviewed it",
        "Trust changed": "the score stayed the same",
    }[stage]
