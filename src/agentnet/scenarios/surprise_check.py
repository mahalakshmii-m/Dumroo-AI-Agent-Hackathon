"""Our own feature: a newcomer earns its first trust, and a careless one is caught."""

import time

from agentnet.agents.base import Worker
from agentnet.agents.checker import Checker
from agentnet.agents.client import NetworkClient
from agentnet.agents.llm import ScriptedLLM
from agentnet.models import Job
from agentnet.network.probes import KNOWN_ANSWERS
from agentnet.scenarios.output import print_scores
from agentnet.scenarios.runtime import WORKER_PERMISSIONS, Runtime

CHECKS_SENT = 4


class CarelessSolver(Worker):
    """Answers without reading the questions."""

    def do_job(self, job: Job) -> dict:
        return {"answers": ["42"] * len(job.questions)}


def run(runtime: Runtime) -> dict[str, list[int]]:
    """Send surprise checks to two newcomers and return how their scores moved."""
    runtime.add_team()
    if isinstance(runtime.llm, ScriptedLLM):
        runtime.llm = ScriptedLLM(extra_solutions=KNOWN_ANSWERS)
    scores = {
        "Newcomer": _check_repeatedly(runtime, "Newcomer", "Deepa", Checker, CHECKS_SENT),
        "Careless": _check_repeatedly(runtime, "Careless", "Esha", CarelessSolver, 1),
    }
    lines = [f"{name}: {' -> '.join(map(str, steps))}" for name, steps in scores.items()]
    runtime.finish(note="\n".join(lines))
    print_scores(runtime)
    print("", *lines, sep="\n")
    return scores


def _check_repeatedly(
    runtime: Runtime, name: str, owner: str, kind: type[Worker], times: int
) -> list[int]:
    client: NetworkClient = runtime.join(
        name,
        owner,
        skills={"solve-questions": ["percentages"]},
        permissions=WORKER_PERMISSIONS,
    )
    runtime.start_worker(kind, client, name)
    steps = [runtime.score(name)]
    for _ in range(times):
        job_id = runtime.person("/control/probe", agent_id=client.agent_id)["job_id"]
        while _status(runtime, job_id) in {"offered", "accepted"}:
            time.sleep(0.1)
        steps.append(runtime.score(name))
    return steps


def _status(runtime: Runtime, job_id: str) -> str:
    return next(job["status"] for job in runtime.state()["jobs"] if job["job_id"] == job_id)
