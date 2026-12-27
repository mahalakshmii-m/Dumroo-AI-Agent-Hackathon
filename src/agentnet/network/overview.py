"""Everything a person sees on the dashboard, gathered from the store in one place."""

from agentnet.models import OPEN_STATUSES, AgentProfile, AgentStatus, Job, JobStatus
from agentnet.network import audit, control, evidence, lifecycle
from agentnet.network.reputation import score_changes
from agentnet.network.store import Store


def build(store: Store) -> dict:
    agents, jobs, run = store.agents(), store.jobs(), store.run()
    log = [{"number": number} | entry for number, entry, _ in store.log()]
    changes = score_changes(log)
    state = {
        "run": run.model_dump(mode="json") if run else None,
        "stopped": control.is_network_stopped(store),
        "broken_log_entry": audit.verify_chain(store),
        "agents": [_describe(agent, agents, jobs, log, changes) for agent in agents],
        "jobs": [job.model_dump(mode="json") for job in jobs],
        "log": [entry | {"is_problem": audit.is_problem(entry)} for entry in log],
    }
    state["brief"] = evidence.collect(state)
    state["lifecycle"] = lifecycle.collect([state])
    return state


def _describe(
    agent: AgentProfile,
    agents: list[AgentProfile],
    jobs: list[Job],
    log: list[dict],
    changes: list[dict],
) -> dict:
    own_changes = [change for change in changes if change["agent_id"] == agent.agent_id]
    return agent.model_dump(mode="json") | {
        "score": own_changes[-1]["after"],
        "score_changes": own_changes,
        "activity": _activity(agent, {one.agent_id: one.name for one in agents}, jobs, log),
    }


def _activity(
    agent: AgentProfile, names: dict[str, str], jobs: list[Job], log: list[dict]
) -> str | None:
    """Say what an agent is doing now, or None when it has no open job."""
    if agent.status is not AgentStatus.ACTIVE:
        return None
    own = [job for job in jobs if job.status in OPEN_STATUSES]
    own = [job for job in own if agent.agent_id in (job.requester_id, job.worker_id)]
    if not own:
        return None
    job = own[-1]
    for entry in reversed(log):
        is_own = (
            entry["actor_id"] == agent.agent_id and entry["details"].get("job_id") == job.job_id
        )
        if entry["action"] == "progress" and is_own:
            return entry["reason"]
    task = job.kind.replace("-", " ")
    if job.requester_id == agent.agent_id:
        worker = names.get(job.worker_id)
        return f"waiting for {worker} to {task}" if worker else f"finding a partner to {task}"
    return f"starting to {task}" if job.status is JobStatus.ACCEPTED else f"asked to {task}"
