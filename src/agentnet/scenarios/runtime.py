"""Starts a fresh network with real agents that talk to it over HTTP."""

import socket
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self, TypeVar

import httpx
import uvicorn

from agentnet.agents.base import Worker
from agentnet.agents.checker import Checker
from agentnet.agents.client import NetworkClient
from agentnet.agents.llm import LLM
from agentnet.agents.planner import Planner
from agentnet.agents.writer import Writer
from agentnet.identity import load_or_create_key
from agentnet.models import Permission, RunInfo
from agentnet.network.app import create_app, operator_token
from agentnet.scenarios.run_log import RunLog

HOST = "127.0.0.1"
A = TypeVar("A", bound=Worker)
WORKER_PERMISSIONS = {Permission.ACCEPT_JOB, Permission.REVIEW}


class Runtime:
    """One network for one run. Everything it saves goes in its own folder."""

    def __init__(self, runs_dir: Path, name: str, llm: LLM, port: int = 0) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self.dir = runs_dir / "runs" / f"{stamp}-{name}"
        self.llm = llm
        self.info = RunInfo(name=name, model=llm.name, started_at=_now())
        self.workers: dict[str, Worker] = {}
        self._shutdown = threading.Event()
        self._threads: list[threading.Thread] = []
        self._clients: list[httpx.Client] = []

        self._socket = socket.socket()
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._socket.bind((HOST, port))
        except OSError:
            self._socket.close()
            raise
        self.url = f"http://{HOST}:{self._socket.getsockname()[1]}"
        app = create_app(self.dir, on_log=RunLog(self.dir / "run.log").add)
        self.token = operator_token(self.dir)
        self._server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        self._person = httpx.Client(base_url=self.url, headers={"x-operator-token": self.token})

    @property
    def dashboard_url(self) -> str:
        """The part after # stays in the browser and is never sent to a server."""
        return f"{self.url}/#token={self.token}"

    def __enter__(self) -> Self:
        self._start_thread(self._server.run, sockets=[self._socket])
        while not self._server.started:
            time.sleep(0.01)
        self.publish()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._shutdown.set()
        self._server.should_exit = True
        for thread in self._threads:
            thread.join(timeout=5)
        for client in [self._person, *self._clients]:
            client.close()

    def _start_thread(self, target: Callable, *args: object, **kwargs: object) -> None:
        thread = threading.Thread(target=target, args=args, kwargs=kwargs, daemon=True)
        thread.start()
        self._threads.append(thread)

    # Agents

    def client(self, name: str, agent_id: str | None = None) -> NetworkClient:
        """Return a client with this name's own key. The name is only a file name here."""
        http = httpx.Client(base_url=self.url, timeout=30)
        self._clients.append(http)
        key = load_or_create_key(self.dir / "keys" / f"{name.lower().replace(' ', '-')}.key")
        return NetworkClient(http, key, agent_id)

    def join(
        self, name: str, owner: str, founder: bool = False, **profile: object
    ) -> NetworkClient:
        client = self.client(name)
        client.register(name=name, owner=owner, **profile)
        if founder:
            self.person("/control/founder", agent_id=client.agent_id)
        return client

    def start_worker(self, kind: type[A], client: NetworkClient, name: str) -> A:
        worker = kind(client, self.llm)
        self.workers[name] = worker
        self._start_thread(worker.run, self._shutdown)
        return worker

    def add_team(self) -> Planner:
        """Add the three founding agents, and return the one that takes requests."""
        planner = self.join(
            "Planner",
            "Asha",
            founder=True,
            permissions={Permission.POST_JOB, Permission.REVIEW},
        )
        writer = self.join(
            "Writer",
            "Bharat",
            founder=True,
            skills={"write-questions": ["percentages", "discounts"]},
            permissions=WORKER_PERMISSIONS,
        )
        checker = self.join(
            "Checker",
            "Chitra",
            founder=True,
            skills={"solve-questions": ["percentages", "discounts", "tax"]},
            permissions=WORKER_PERMISSIONS,
        )
        self.start_worker(Writer, writer, "Writer")
        self.start_worker(Checker, checker, "Checker")
        return Planner(planner, self.llm)

    # The person

    def person(self, path: str, **content: object) -> dict:
        """Do something only a person may do."""
        response = self._person.post(path, json=content)
        response.raise_for_status()
        return response.json()

    def publish(self, **changes: object) -> None:
        """Tell the dashboard how this run stands, and what came out of it."""
        self.info = self.info.model_copy(update=changes)
        self.person("/control/result", **self.info.model_dump(mode="json"))

    def finish(self, status: str = "finished", **result: object) -> None:
        self.publish(status=status, finished_at=_now(), **result)

    def state(self) -> dict:
        response = self._person.get("/state")
        response.raise_for_status()
        return response.json()

    def score(self, name: str) -> int:
        return next(agent["score"] for agent in self.state()["agents"] if agent["name"] == name)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")
