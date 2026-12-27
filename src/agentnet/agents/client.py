"""How an agent talks to the network. Signs every request."""

import json

import httpx
from nacl.signing import SigningKey

from agentnet.errors import Refused
from agentnet.identity import agent_id_from_public_key, sign_request
from agentnet.models import (
    AgentProfile,
    Candidate,
    CheckResult,
    Job,
    NewJob,
    Progress,
    Registration,
    Review,
)


class NetworkClient:
    def __init__(self, http: httpx.Client, key: SigningKey, agent_id: str | None = None) -> None:
        """`agent_id` is only ever set by the impersonation attack, to claim a false ID."""
        self.http = http
        self.public_key = bytes(key.verify_key)
        self.agent_id = agent_id or agent_id_from_public_key(self.public_key)
        self._key = key

    def _send(self, method: str, path: str, content: object = None) -> object:
        body = b"" if content is None else json.dumps(content).encode()
        headers = sign_request(self._key, self.agent_id, method, path, body)
        headers["content-type"] = "application/json"
        response = self.http.request(method, path, content=body, headers=headers)
        if response.is_success:
            return response.json()
        try:
            reason = response.json()["refused"]
        except (ValueError, KeyError):
            reason = f"unexpected reply: {response.text[:200]}"
        raise Refused(response.status_code, reason)

    def register(self, **profile: object) -> AgentProfile:
        registration = Registration(public_key=self.public_key.hex(), **profile)
        reply = self._send("POST", "/agents", registration.model_dump(mode="json"))
        return AgentProfile.model_validate(reply)

    def post_job(self, new: NewJob) -> Job:
        return Job.model_validate(self._send("POST", "/jobs", new.model_dump(mode="json")))

    def get_job(self, job_id: str) -> Job:
        return Job.model_validate(self._send("GET", f"/jobs/{job_id}"))

    def find_candidates(self, job_id: str) -> list[Candidate]:
        reply = self._send("GET", f"/jobs/{job_id}/candidates")
        return [Candidate.model_validate(candidate) for candidate in reply]

    def hire(self, job_id: str, worker_id: str) -> None:
        self._send("POST", f"/jobs/{job_id}/hire", {"worker_id": worker_id})

    def check_inbox(self) -> Job | None:
        reply = self._send("GET", "/inbox")
        return Job.model_validate(reply) if reply else None

    def accept(self, job_id: str) -> None:
        self._send("POST", f"/jobs/{job_id}/accept")

    def progress(self, job_id: str, message: str, problem: bool = False) -> None:
        progress = Progress(job_id=job_id, message=message[:300], problem=problem)
        self._send("POST", "/progress", progress.model_dump())

    def cancel(self, job_id: str, reason: str) -> None:
        self._send("POST", f"/jobs/{job_id}/cancel", {"reason": reason[:300]})

    def submit(self, job_id: str, result: dict) -> CheckResult:
        return CheckResult.model_validate(self._send("POST", f"/jobs/{job_id}/result", result))

    def review(self, job_id: str, rating: int, comment: str) -> None:
        review = Review(job_id=job_id, rating=rating, comment=comment[:300])
        self._send("POST", "/reviews", review.model_dump())
