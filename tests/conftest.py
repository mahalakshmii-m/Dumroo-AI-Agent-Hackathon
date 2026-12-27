"""Shared fixtures. Every test gets its own network in a temporary folder."""

from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from nacl.signing import SigningKey

from agentnet.agents.client import NetworkClient
from agentnet.agents.llm import ScriptedLLM
from agentnet.models import NewJob, Permission
from agentnet.network.app import create_app, operator_token
from agentnet.scenarios.runtime import Runtime

ALL_PERMISSIONS = set(Permission)


class Network:
    """The server without a real port, for tests that drive agents step by step."""

    def __init__(self, data_dir) -> None:
        self.http = TestClient(create_app(data_dir))
        self.token = operator_token(data_dir)
        self.db_path = data_dir / "network.db"

    def join(self, name: str, founder: bool = False, **profile) -> NetworkClient:
        client = NetworkClient(self.http, SigningKey.generate())
        defaults = {
            "owner": f"Owner of {name}",
            "skills": {"write-questions": ["percentages"], "solve-questions": ["percentages"]},
            "permissions": ALL_PERMISSIONS,
        }
        client.register(name=name, **(defaults | profile))
        if founder:
            assert self.person("/control/founder", agent_id=client.agent_id).is_success
        return client

    def person(self, path: str, **content):
        return self.http.post(path, json=content, headers={"x-operator-token": self.token})

    def state(self) -> dict:
        return self.http.get("/state", headers={"x-operator-token": self.token}).json()

    def score(self, client: NetworkClient) -> int:
        agents = self.state()["agents"]
        return next(agent["score"] for agent in agents if agent["agent_id"] == client.agent_id)


@pytest.fixture
def network(tmp_path) -> Network:
    return Network(tmp_path)


@pytest.fixture
def runtime(tmp_path) -> Iterator[Runtime]:
    with Runtime(tmp_path, "test", ScriptedLLM()) as running:
        yield running


@pytest.fixture
def do_job() -> Callable[..., str]:
    """Take one easy job from posting to a checked result, and return its ID."""

    def run(requester: NetworkClient, worker: NetworkClient, answer: str = "5") -> str:
        job = requester.post_job(
            NewJob(kind="write-questions", topics=["percentages"], difficulties=["easy"])
        )
        requester.hire(job.job_id, worker.agent_id)
        worker.accept(job.job_id)
        question = {
            "text": "What is 50% of the 10 sweets in this jar?",
            "expression": "0.5 * 10",
            "answer": answer,
            "difficulty": "easy",
        }
        worker.submit(job.job_id, {"questions": [question]})
        return job.job_id

    return run
