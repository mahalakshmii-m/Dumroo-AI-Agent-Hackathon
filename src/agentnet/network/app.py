"""The HTTP server. Routes stay thin and call the other modules in this package."""

import hmac
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from agentnet.errors import Refused
from agentnet.identity import write_private_file
from agentnet.models import (
    AgentProfile,
    Candidate,
    CheckResult,
    Job,
    NewJob,
    Progress,
    Registration,
    Review,
    RunInfo,
)
from agentnet.network import auth, control, jobs, overview
from agentnet.network.store import Store

DASHBOARD = Path(__file__).parent.parent / "dashboard"
LOG_ENTRIES_SHOWN = 500


LogListener = Callable[[Store, int, dict], None]


class Hire(BaseModel):
    worker_id: str


class Reason(BaseModel):
    reason: str = Field(default="no reason given", max_length=300)


class Target(Reason):
    agent_id: str | None = Field(default=None, description="Leave out to mean the whole network")


class Decision(Reason):
    passed: bool


def operator_token(data_dir: Path) -> str:
    """Read the person's token, creating it on the first run."""
    path = data_dir / "operator_token"
    if not path.exists():
        write_private_file(path, secrets.token_urlsafe(24).encode())
    return path.read_text()


def signed_path(request: Request) -> str:
    query = request.url.query
    return f"{request.url.path}?{query}" if query else request.url.path


def create_app(data_dir: Path, on_log: LogListener | None = None) -> FastAPI:
    """Build the server. `on_log` is called with each log entry as soon as it is saved."""
    store = Store(data_dir / "network.db")
    if on_log:
        store.on_log = lambda number, entry: on_log(store, number, entry)
    token = operator_token(data_dir)
    app = FastAPI(title="AI Agent Network")

    @app.exception_handler(Refused)
    async def explain_refusal(_: Request, refusal: Refused) -> JSONResponse:
        return JSONResponse({"refused": refusal.reason}, status_code=refusal.status)

    async def signed_agent(request: Request) -> AgentProfile:
        body = await request.body()
        with store.transaction():
            return auth.authenticate(
                store, request.method, signed_path(request), request.headers, body
            )

    def person(x_operator_token: Annotated[str, Header()] = "") -> None:
        if not hmac.compare_digest(x_operator_token.encode(), token.encode()):
            raise Refused(401, "this needs the operator token")

    Sender = Annotated[AgentProfile, Depends(signed_agent)]
    only_person = [Depends(person)]

    # Anyone

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def dashboard() -> FileResponse:
        return FileResponse(DASHBOARD / "index.html")

    app.mount("/static", StaticFiles(directory=DASHBOARD))

    # Agents: every request is signed

    @app.post("/agents")
    async def register(request: Request, registration: Registration) -> AgentProfile:
        body = await request.body()
        with store.transaction():
            return auth.register(store, registration, signed_path(request), request.headers, body)

    @app.get("/agents")
    def list_agents(sender: Sender) -> list[AgentProfile]:
        with store.transaction():
            return store.agents()

    @app.post("/jobs")
    def post_job(sender: Sender, new: NewJob) -> Job:
        with store.transaction():
            return jobs.post_job(store, sender, new)

    @app.get("/jobs/{job_id}")
    def get_job(sender: Sender, job_id: str) -> dict:
        with store.transaction():
            job = jobs.get_job(store, job_id, sender)
        if job.requester_id == sender.agent_id and not job.is_probe:
            return job.model_dump(mode="json")
        return jobs.worker_view(job)

    @app.get("/jobs/{job_id}/candidates")
    def candidates(sender: Sender, job_id: str) -> list[Candidate]:
        with store.transaction():
            return jobs.find_candidates(store, sender, job_id)

    @app.post("/jobs/{job_id}/hire")
    def hire(sender: Sender, job_id: str, choice: Hire) -> Job:
        with store.transaction():
            return jobs.hire(store, sender, job_id, choice.worker_id)

    @app.post("/jobs/{job_id}/accept")
    def accept(sender: Sender, job_id: str) -> dict:
        with store.transaction():
            return jobs.worker_view(jobs.accept(store, sender, job_id))

    @app.post("/jobs/{job_id}/cancel")
    def cancel(sender: Sender, job_id: str, why: Reason) -> dict:
        with store.transaction():
            return jobs.worker_view(jobs.cancel(store, sender, job_id, why.reason))

    @app.post("/jobs/{job_id}/result")
    def submit_result(sender: Sender, job_id: str, result: dict) -> CheckResult:
        with store.transaction():
            return jobs.submit_result(store, sender, job_id, result)

    @app.post("/progress")
    def report_progress(sender: Sender, progress: Progress) -> dict[str, str]:
        with store.transaction():
            jobs.report_progress(store, sender, progress)
        return {"status": "recorded"}

    @app.get("/inbox")
    def inbox(sender: Sender) -> dict | None:
        with store.transaction():
            job = jobs.next_offer(store, sender)
        return jobs.worker_view(job) if job else None

    @app.post("/reviews")
    def review(sender: Sender, review: Review) -> dict[str, str]:
        with store.transaction():
            jobs.add_review(store, sender, review)
        return {"status": "recorded"}

    # The person: every request carries the operator token

    @app.get("/state", dependencies=only_person)
    def state() -> dict:
        with store.transaction():
            everything = overview.build(store)
        return everything | {"log": everything["log"][-LOG_ENTRIES_SHOWN:]}

    @app.post("/control/result", dependencies=only_person)
    def publish_run(info: RunInfo) -> dict[str, str]:
        with store.transaction():
            store.save_run(info)
        return {"status": "saved"}

    @app.post("/control/founder", dependencies=only_person)
    def founder(target: Target) -> dict[str, str]:
        with store.transaction():
            control.name_founder(store, target.agent_id or "")
        return {"status": "done"}

    @app.post("/control/stop", dependencies=only_person)
    def stop(target: Target) -> dict[str, str]:
        with store.transaction():
            if target.agent_id is None:
                control.stop_everything(store, target.reason)
            else:
                control.stop_agent(store, target.agent_id, target.reason)
        return {"status": "stopped"}

    @app.post("/control/resume", dependencies=only_person)
    def resume(target: Target) -> dict[str, str]:
        with store.transaction():
            control.resume(store, target.agent_id)
        return {"status": "resumed"}

    @app.post("/control/probe", dependencies=only_person)
    def probe(target: Target) -> dict[str, str]:
        with store.transaction():
            worker = control.get_agent(store, target.agent_id or "")
            return {"job_id": jobs.send_probe(store, worker).job_id}

    @app.post("/control/jobs/{job_id}/decision", dependencies=only_person)
    def decide(job_id: str, decision: Decision) -> dict[str, str]:
        with store.transaction():
            control.settle_dispute(store, job_id, decision.passed, decision.reason)
        return {"status": "settled"}

    return app
