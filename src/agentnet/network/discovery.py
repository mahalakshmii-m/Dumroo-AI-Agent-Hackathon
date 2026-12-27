"""Finds the right partner for a job without a person choosing."""

from collections.abc import Collection

from agentnet import config
from agentnet.models import AgentProfile, AgentStatus, Candidate, Job, Permission


def rank_candidates(
    job: Job,
    requester: AgentProfile,
    agents: list[AgentProfile],
    scores: dict[str, int],
    busy: Collection[str],
    failed_before: Collection[str] = (),
    disputed_before: Collection[str] = (),
) -> list[Candidate]:
    """Return every agent considered, best first, each with its reason.

    `failed_before` and `disputed_before` are agents that already tried this same work.
    """

    def reason_to_skip(agent: AgentProfile) -> str | None:
        if agent.status is not AgentStatus.ACTIVE:
            return f"is {agent.status}"
        if job.kind not in agent.skills:
            return f"does not offer {job.kind}"
        if Permission.ACCEPT_JOB not in agent.permissions:
            return "is not allowed to accept jobs"
        if agent.owner.casefold() == requester.owner.casefold():
            return "has the same owner as the agent that is hiring"
        if agent.agent_id in failed_before:
            return "already failed this work"
        if agent.agent_id in busy:
            return "is busy with another job"
        return None

    def consider(agent: AgentProfile) -> Candidate:
        skip = reason_to_skip(agent)
        if skip:
            return Candidate(agent_id=agent.agent_id, name=agent.name, eligible=False, reason=skip)
        trust = scores[agent.agent_id]
        fit = len(set(job.topics) & set(agent.skills[job.kind])) / len(set(job.topics))
        reason = f"trust {trust}, covers {fit:.0%} of the topics"
        if agent.agent_id in disputed_before:
            reason += ", ranked last because its earlier work on this is disputed"
        return Candidate(
            agent_id=agent.agent_id,
            name=agent.name,
            eligible=True,
            rank_score=round(config.TRUST_WEIGHT * trust / 100 + config.SKILL_FIT_WEIGHT * fit, 3),
            reason=reason,
        )

    def order(candidate: Candidate) -> tuple[bool, bool, float]:
        return (
            not candidate.eligible,
            candidate.agent_id in disputed_before,
            -candidate.rank_score,
        )

    others = [agent for agent in agents if agent.agent_id != requester.agent_id]
    return sorted((consider(agent) for agent in others), key=order)
