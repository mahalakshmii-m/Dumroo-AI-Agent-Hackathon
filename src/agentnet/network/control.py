"""What a person can do: name founders, stop, resume and settle disputes."""

from agentnet.errors import Refused
from agentnet.models import OPEN_STATUSES, AgentProfile, AgentStatus, JobStatus
from agentnet.network import audit
from agentnet.network.store import Store

STOPPED = "stopped"


def is_network_stopped(store: Store) -> bool:
    return store.flag(STOPPED)


def refuse_if_network_stopped(store: Store) -> None:
    if is_network_stopped(store):
        raise Refused(403, "a person has stopped the network")


def get_agent(store: Store, agent_id: str) -> AgentProfile:
    agent = store.agent(agent_id)
    if agent is None:
        raise Refused(404, "there is no such agent")
    return agent


def name_founder(store: Store, agent_id: str) -> None:
    """Give an agent its first trust. Someone has to be trusted before anyone can vouch."""
    agent = get_agent(store, agent_id)
    if any(
        entry["action"] == "founder_named" and entry["details"]["agent_id"] == agent_id
        for _, entry, _ in store.log()
    ):
        raise Refused(409, f"{agent.name} is already a founder")
    audit.record(
        store,
        audit.PERSON,
        "founder_named",
        f"{agent.name} is trusted from the start",
        agent_id=agent_id,
    )


def stop_agent(store: Store, agent_id: str, reason: str) -> None:
    """Refuse the agent's requests from now on and cancel its open jobs."""
    agent = get_agent(store, agent_id)
    store.set_agent_status(agent, AgentStatus.STOPPED)
    audit.record(store, audit.PERSON, "agent_stopped", reason, agent_id=agent_id)
    _cancel_open_jobs(store, agent_id)


def suspend(store: Store, agent: AgentProfile, reason: str) -> None:
    """The network's own version of a stop. Only a person can undo it."""
    store.set_agent_status(agent, AgentStatus.SUSPENDED)
    audit.record(store, audit.NETWORK, "agent_suspended", reason, agent_id=agent.agent_id)
    _cancel_open_jobs(store, agent.agent_id)


def stop_everything(store: Store, reason: str) -> None:
    """Stop the whole network."""
    store.set_flag(STOPPED, True)
    audit.record(store, audit.PERSON, "network_stopped", reason)
    _cancel_open_jobs(store)


def resume(store: Store, agent_id: str | None = None) -> None:
    """Let one agent, or the whole network, continue. Cancelled jobs stay cancelled."""
    if agent_id is None:
        store.set_flag(STOPPED, False)
        audit.record(store, audit.PERSON, "network_resumed", "a person resumed the network")
        return
    store.set_agent_status(get_agent(store, agent_id), AgentStatus.ACTIVE)
    audit.record(
        store, audit.PERSON, "agent_resumed", "a person resumed the agent", agent_id=agent_id
    )


def settle_dispute(store: Store, job_id: str, passed: bool, reason: str) -> None:
    """Record a person's decision on disputed work, or overturn a failed check."""
    job = store.job(job_id)
    if job is None or job.is_probe or job.status not in {JobStatus.DISPUTED, JobStatus.FAILED}:
        raise Refused(409, "that job is not waiting for a decision")
    status = JobStatus.PASSED if passed else JobStatus.FAILED
    store.save_job(job.model_copy(update={"status": status}))
    audit.record(
        store,
        audit.PERSON,
        "dispute_settled",
        reason,
        job_id=job_id,
        passed=passed,
        worker_id=job.worker_id,
    )


def _cancel_open_jobs(store: Store, agent_id: str | None = None) -> None:
    for job in store.jobs():
        concerns_agent = agent_id is None or agent_id in (job.requester_id, job.worker_id)
        if concerns_agent and job.status in OPEN_STATUSES:
            store.save_job(job.model_copy(update={"status": JobStatus.CANCELLED}))
            audit.record(
                store,
                audit.NETWORK,
                "job_cancelled",
                "stopped before it finished",
                job_id=job.job_id,
            )
