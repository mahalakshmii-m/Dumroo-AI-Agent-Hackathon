"""What one run proves about the hackathon brief, worked out from its data and never assumed.

The dashboard shows this list, and `agentnet verify` builds its table from it.
"""

from collections.abc import Callable

from agentnet.network.lifecycle import starting_score

SHOWN, NOT_SHOWN, FAILED = "shown", "not shown", "failed"
Finding = tuple[str, str]


def collect(state: dict) -> list[dict]:
    """Return each point of the brief with its status, evidence and the command that shows it."""
    items = []
    for key, title, command, find in POINTS:
        status, evidence = find(state)
        items.append(
            {"key": key, "title": title, "status": status, "evidence": evidence, "command": command}
        )
    return items


# The five objectives


def _profiles(state: dict) -> Finding:
    agents = state["agents"]
    if not agents:
        return NOT_SHOWN, "No agent has joined yet."
    if not all(agent["owner"] and agent["permissions"] for agent in agents):
        return NOT_SHOWN, "An agent has no permissions."
    example = next((agent for agent in agents if agent["skills"]), agents[0])
    can = " and ".join(example["skills"]) or "post jobs"
    allowed = " and ".join(sorted(example["permissions"])).replace("_", " ")
    return SHOWN, (
        f"{len(agents)} profiles. {example['name']}: owner {example['owner']}, "
        f"can {can}, may {allowed}."
    )


def _discovery(state: dict) -> Finding:
    workers = {job["job_id"]: job["worker_id"] for job in state["jobs"]}
    choices = []
    for entry in _entries(state, "partner_chosen"):
        candidates = entry["details"]["candidates"]
        if candidates[0]["agent_id"] == workers[entry["details"]["job_id"]]:
            choices.append((_name(state, entry["actor_id"]), candidates))
    if not choices:
        return NOT_SHOWN, "No agent has hired the best-ranked partner yet."
    who, candidates = max(choices, key=lambda choice: sum(one["eligible"] for one in choice[1]))
    best = candidates[0]
    return SHOWN, (
        f"{who} looked at {len(candidates)} agents and chose {best['name']} "
        f"({best['rank_score']:.2f}: {best['reason']}). No person was involved."
    )


def _teamwork(state: dict) -> Finding:
    sheet = (state["run"] or {}).get("worksheet")
    if not sheet or not sheet["questions"]:
        return NOT_SHOWN, "There is no finished worksheet yet."
    team = {
        agent_id
        for job in state["jobs"]
        if job["status"] in {"passed", "disputed"} and not job["is_probe"]
        for agent_id in (job["requester_id"], job["worker_id"])
    }
    names = [agent["name"] for agent in state["agents"] if agent["agent_id"] in team]
    if len(names) < 3:
        return NOT_SHOWN, "Fewer than three agents took part."
    left_out = len(sheet["needs_person"])
    return SHOWN, (
        f"{_join(names)} made a worksheet with {len(sheet['questions'])} confirmed questions"
        + (f" and left {left_out} for a person." if left_out else ".")
    )


def _trust(state: dict) -> Finding:
    """Joining and being named a founder do not count as earning trust."""
    rose, fell = [], []
    for agent in state["agents"]:
        start = starting_score(agent)
        text = f"{agent['name']} {start} → {agent['score']}"
        if agent["score"] > start:
            rose.append(text)
        elif agent["score"] < start:
            fell.append(text)
    if rose and fell:
        return SHOWN, f"Gained: {', '.join(rose)}. Lost: {', '.join(fell)}."
    if rose or fell:
        return NOT_SHOWN, f"Only {'gains' if rose else 'losses'} so far: {', '.join(rose or fell)}."
    return NOT_SHOWN, "No score has changed yet."


def _human_control(state: dict) -> Finding:
    """A stop counts only if nothing that was stopped did anything afterwards."""
    stops = [entry for entry in _entries(state, "agent_stopped", "network_stopped")]
    if not stops:
        return NOT_SHOWN, "Every action has a logged reason, but nobody has pressed Stop."
    stop = stops[0]
    target = stop["details"].get("agent_id")
    later = [entry for entry in state["log"] if entry["number"] > stop["number"]]
    resumed = next(
        (
            entry["number"]
            for entry in later
            if entry["action"] == "network_resumed"
            or (entry["action"] == "agent_resumed" and entry["details"]["agent_id"] == target)
        ),
        None,
    )
    later = [entry for entry in later if resumed is None or entry["number"] < resumed]
    agent_ids = {target} if target else {agent["agent_id"] for agent in state["agents"]}
    who = _name(state, target) if target else "the whole network"
    if any(entry["actor_id"] in agent_ids for entry in later):
        return FAILED, f"A person stopped {who}, but it still did something afterwards."
    cancelled = sum(
        entry["action"] == "job_cancelled" and entry["actor_id"] == "network" for entry in later
    )
    return SHOWN, (
        f"A person stopped {who}. The network cancelled {cancelled} open job"
        f"{'' if cancelled == 1 else 's'}, and it did nothing afterwards."
    )


# The three attacks


def _impersonation(state: dict) -> Finding:
    report = _report(state, "impersonation")
    if report is None:
        return NOT_SHOWN, "This attack was not run."
    culprit = _agent(state, report["bad_agent"])
    traced = any(
        entry["details"]["culprit_id"] == culprit["agent_id"]
        for entry in _entries(state, "impersonation")
    )
    replay_refused = any(
        entry["details"]["claimed_id"] != culprit["agent_id"]
        for entry in _entries(state, "request_refused")
    )
    name_refused = _entries(state, "registration_refused")
    if report["got_through"] or not (traced and replay_refused and name_refused):
        return FAILED, f"It got through. {report['explanation']}"
    return SHOWN, (
        f"Forged, replayed and copied-name requests refused. {_scores(state, report)}, "
        f"{culprit['status']}."
    )


def _fake_reviews(state: dict) -> Finding:
    report = _report(state, "fake-reviews")
    if report is None:
        return NOT_SHOWN, "This attack was not run."
    booster = _agent(state, report["bad_agent"])["agent_id"]
    weights = [
        entry["details"]["weight"]
        for entry in _entries(state, "reviewed")
        if entry["details"]["subject_id"] == booster
    ]
    if report["got_through"] or sum(weights) > 0 or not weights:
        return FAILED, f"It got through. {report['explanation']}"
    refused = len(_entries(state, "review_refused"))
    return (
        SHOWN,
        f"{refused} reviews refused, {len(weights)} counted as zero. {_scores(state, report)}.",
    )


def _bad_work(state: dict) -> Finding:
    report = _report(state, "bad-work")
    if report is None:
        return NOT_SHOWN, "This attack was not run."
    slacker = _agent(state, report["bad_agent"])["agent_id"]
    statuses = {job["status"] for job in state["jobs"] if job["worker_id"] == slacker}
    if report["got_through"] or "passed" in statuses:
        return FAILED, f"It got through. {report['explanation']}"
    if not statuses & {"failed", "disputed"}:
        return NOT_SHOWN, f"{report['bad_agent']} never returned any work."
    if _entries(state, "dispute_settled"):
        how = "A person decided it was bad"
    elif "failed" in statuses:
        how = "The checks failed it"
    else:
        how = "Checker disagreed, so no credit"
    sheet = state["run"]["worksheet"]
    done = len(sheet["questions"]) if sheet else 0
    return SHOWN, f"{how}. {_scores(state, report)}. The worksheet has {done} confirmed questions."


# Our own feature


def _surprise_checks(state: dict) -> Finding:
    checked = _entries(state, "probe_checked")
    passed = {e["details"]["worker_id"] for e in checked if e["details"]["passed"]}
    failed = {e["details"]["worker_id"] for e in checked if not e["details"]["passed"]}
    if not (passed - failed and failed - passed):
        return NOT_SHOWN, "This needs one agent that passes and one that fails."
    paths = []
    for agent in state["agents"]:
        if agent["agent_id"] in passed ^ failed:
            steps = agent["score_changes"]
            paths.append(f"{agent['name']} {steps[0]['after']} → {steps[-1]['after']}")
    return SHOWN, f"{len(checked)} secret checks. {', '.join(paths)}."


POINTS: list[tuple[str, str, str, Callable[[dict], Finding]]] = [
    ("profiles", "1. Agent profiles", "demo", _profiles),
    ("discovery", "2. Discovery", "demo", _discovery),
    ("teamwork", "3. Teamwork", "demo", _teamwork),
    ("trust", "4. Trust gained and lost", "attack bad-work", _trust),
    (
        "control",
        "5. Human control",
        "demo --llm scripted --delay 3 --keep-open, then press Stop on Writer",
        _human_control,
    ),
    ("impersonation", "Attack: impersonation", "attack impersonation", _impersonation),
    ("fake-reviews", "Attack: fake reviews", "attack fake-reviews", _fake_reviews),
    ("bad-work", "Attack: bad work", "attack bad-work", _bad_work),
    ("surprise-checks", "Our own: surprise checks", "surprise-check", _surprise_checks),
]


def _entries(state: dict, *actions: str) -> list[dict]:
    return [entry for entry in state["log"] if entry["action"] in actions]


def _agent(state: dict, name: str) -> dict:
    return next(agent for agent in state["agents"] if agent["name"] == name)


def _name(state: dict, agent_id: str) -> str:
    return next((a["name"] for a in state["agents"] if a["agent_id"] == agent_id), agent_id)


def _report(state: dict, attack: str) -> dict | None:
    report = (state["run"] or {}).get("report")
    return report if report and report["attack"].startswith(attack) else None


def _scores(state: dict, report: dict) -> str:
    """The score now, which a person's decision may have changed since the report."""
    now = _agent(state, report["bad_agent"])["score"]
    return f"{report['bad_agent']} {report['score_before']} → {now}"


def _join(names: list[str]) -> str:
    return f"{', '.join(names[:-1])} and {names[-1]}"
