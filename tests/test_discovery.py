"""Tests for choosing a partner."""

import pytest

from agentnet.errors import Refused
from agentnet.models import AgentProfile, AgentStatus, Job, Permission
from agentnet.network.discovery import rank_candidates


def agent(name, **changes):
    values = {
        "agent_id": name,
        "public_key": "0" * 64,
        "name": name,
        "owner": f"Owner of {name}",
        "skills": {"write-questions": ["percentages", "tax"]},
        "permissions": {Permission.ACCEPT_JOB},
    }
    return AgentProfile(**(values | changes))


BOSS = agent("boss")
JOB = Job(job_id="1", kind="write-questions", topics=["percentages", "tax"], requester_id="boss")


def rank(*agents, scores=None, **options):
    scores = {one.agent_id: 50 for one in agents} | (scores or {})
    return rank_candidates(
        JOB, BOSS, [BOSS, *agents], scores, options.pop("busy", set()), **options
    )


def test_most_trusted_comes_first_and_the_requester_is_left_out():
    ranked = rank(agent("low"), agent("high"), scores={"high": 80})
    assert [one.name for one in ranked] == ["high", "low"]


def test_better_skill_fit_wins_at_equal_trust():
    partial = agent("partial", skills={"write-questions": ["tax"]})
    assert rank(partial, agent("full"))[0].name == "full"


@pytest.mark.parametrize(
    ("changes", "options", "reason"),
    [
        ({"status": AgentStatus.STOPPED}, {}, "stopped"),
        ({"skills": {}}, {}, "does not offer"),
        ({"permissions": set()}, {}, "not allowed"),
        ({"owner": "OWNER OF BOSS"}, {}, "same owner"),
        ({}, {"busy": {"x"}}, "busy"),
        ({}, {"failed_before": {"x"}}, "already failed"),
    ],
)
def test_unsuitable_agents_are_skipped_with_a_reason(changes, options, reason):
    (candidate,) = rank(agent("x", **changes), **options)
    assert not candidate.eligible
    assert reason in candidate.reason


def test_disputed_agent_is_ranked_last_but_still_possible():
    ranked = rank(agent("a"), agent("b"), scores={"a": 90}, disputed_before={"a"})
    assert [one.name for one in ranked] == ["b", "a"]
    assert ranked[1].eligible


def test_server_refuses_an_unsuitable_hire_and_missing_permission(network, do_job):
    boss = network.join("Boss", owner="Asha")
    friend = network.join("Friend", owner="asha")
    with pytest.raises(Refused, match="cannot take this job"):
        do_job(boss, friend)
    with pytest.raises(Refused, match="post_job"):
        do_job(network.join("Limited", permissions={Permission.ACCEPT_JOB}), friend)
