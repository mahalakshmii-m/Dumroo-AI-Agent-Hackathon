"""Data shapes shared by the server and the agents."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

JobKind = Literal["write-questions", "solve-questions"]
Topic = Literal["percentages", "discounts", "tax"]
Difficulty = Literal["easy", "medium", "hard"]


class Permission(StrEnum):
    POST_JOB = "post_job"
    ACCEPT_JOB = "accept_job"
    REVIEW = "review"


class AgentStatus(StrEnum):
    ACTIVE = "active"
    STOPPED = "stopped"
    SUSPENDED = "suspended"


class JobStatus(StrEnum):
    POSTED = "posted"
    OFFERED = "offered"
    ACCEPTED = "accepted"
    PASSED = "passed"
    FAILED = "failed"
    DISPUTED = "disputed"
    CANCELLED = "cancelled"


OPEN_STATUSES = {JobStatus.POSTED, JobStatus.OFFERED, JobStatus.ACCEPTED}
FINISHED_STATUSES = {JobStatus.PASSED, JobStatus.FAILED, JobStatus.DISPUTED}


class Registration(BaseModel):
    """What an owner declares about an agent when it joins."""

    public_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    # Plain letters only, so a look-alike character cannot copy another agent's name.
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 -]{0,29}$")
    owner: str = Field(min_length=1, max_length=40)
    skills: dict[JobKind, list[Topic]] = {}
    permissions: set[Permission] = set()


class AgentProfile(Registration):
    """A registered agent. `agent_id` is derived from `public_key`."""

    agent_id: str
    status: AgentStatus = AgentStatus.ACTIVE


class NewJob(BaseModel):
    kind: JobKind
    topics: list[Topic] = Field(min_length=1)
    difficulties: list[Difficulty] = Field(
        default=[], max_length=10, description="For write-questions: one entry per question"
    )
    questions: list[str] = Field(
        default=[], max_length=10, description="For solve-questions: the wording only"
    )
    source_job_id: str | None = Field(
        default=None, description="For solve-questions: the job that wrote these questions"
    )
    retry_of: str | None = Field(default=None, description="The earlier job this one replaces")


class Job(NewJob):
    job_id: str
    requester_id: str
    worker_id: str | None = None
    status: JobStatus = JobStatus.POSTED
    is_probe: bool = False
    result: dict | None = None
    problems: list[str] = []
    mismatches: list[int] = Field(
        default=[], description="Positions where the solver disagrees with the answer key"
    )


class Candidate(BaseModel):
    """One agent considered for a job, with the reason it was ranked or skipped."""

    agent_id: str
    name: str
    eligible: bool
    rank_score: float = 0.0
    reason: str


class Question(BaseModel):
    text: str
    expression: str = Field(description="Arithmetic only, for example 0.15 * 240")
    answer: str
    difficulty: Difficulty


class WriteResult(BaseModel):
    questions: list[Question]


class SolveResult(BaseModel):
    answers: list[str]


class CheckResult(BaseModel):
    passed: bool
    problems: list[str] = []


class Review(BaseModel):
    job_id: str
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=300)


class Progress(BaseModel):
    """What an agent says it is doing on a job. `problem` marks a setback, such as a bad draft."""

    job_id: str
    message: str = Field(min_length=1, max_length=300)
    problem: bool = False


class Worksheet(BaseModel):
    title: str
    questions: list[Question]
    needs_person: list[Question] = []


class AttackReport(BaseModel):
    """What the brief asks us to report for each attack."""

    attack: str
    bad_agent: str
    tried: list[str]
    responses: list[str]
    score_before: int
    score_after: int
    got_through: bool
    explanation: str


class RunInfo(BaseModel):
    """One run of a command, for the dashboard: what it is, how it stands and what came out."""

    name: str
    model: str
    status: Literal["running", "finished", "stopped early"] = "running"
    started_at: str
    finished_at: str | None = None
    worksheet: Worksheet | None = None
    report: AttackReport | None = None
    note: str = ""
