"""The loop every worker runs: poll for work, do it, submit it, stop when refused."""

import threading
from abc import ABC, abstractmethod

import httpx

from agentnet import config
from agentnet.agents.client import NetworkClient
from agentnet.agents.llm import LLM, LLMError
from agentnet.errors import Refused
from agentnet.models import Job


class Worker(ABC):
    def __init__(self, client: NetworkClient, llm: LLM) -> None:
        self.client = client
        self.llm = llm
        self.stopped_because: str | None = None

    @abstractmethod
    def do_job(self, job: Job) -> dict:
        """Do one job and return the result to submit."""

    def report(self, job: Job, message: str, problem: bool = False) -> None:
        """Say what this agent is doing. Only a stop matters here; other failures do not."""
        try:
            self.client.progress(job.job_id, message, problem)
        except Refused as refusal:
            if refusal.status == 403:
                raise
        except httpx.HTTPError:
            pass

    def run(self, shutdown: threading.Event) -> None:
        """Work until the program ends or the network refuses this agent."""
        while not shutdown.is_set():
            try:
                if not self.work_once():
                    shutdown.wait(config.POLL_SECONDS)
            except Refused as refusal:
                if refusal.status == 403:
                    self.stopped_because = refusal.reason
                    return
                # A 409 means the job was cancelled while we worked. Look for the next one.
                if refusal.status != 409:
                    raise

    def work_once(self) -> bool:
        """Do the next job, if there is one."""
        job = self.client.check_inbox()
        if job is None:
            return False
        self.client.accept(job.job_id)
        try:
            result = self.do_job(job)
        except LLMError as error:
            self.client.cancel(job.job_id, f"could not finish: {error}")
            return True
        self.client.submit(job.job_id, result)
        self.client.review(job.job_id, 5, "the job said clearly what was needed")
        return True
