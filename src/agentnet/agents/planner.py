"""Turns the teacher's request into a blueprint, hires partners and assembles the worksheet."""

import time

from agentnet import config
from agentnet.agents.client import NetworkClient
from agentnet.agents.llm import LLM, Blueprint
from agentnet.models import (
    FINISHED_STATUSES,
    Job,
    JobStatus,
    NewJob,
    Question,
    Worksheet,
    WriteResult,
)

EASIEST_FIRST = ["easy", "medium", "hard"]
PROMPT = """A teacher asks: "{request}"

Plan the worksheet.
- "title": a short title that names the class.
- "topics": the topics that fit the request.
- "question_count": how many questions the teacher asks for, as a number.
- "difficulties": exactly "question_count" entries, one per question, easiest first.
  Use a mix if the teacher does not say. For four questions: easy, medium, medium, hard."""


class NoPartnerError(Exception):
    """Nobody on the network can take the job, or everyone who tried has failed."""


class Planner:
    def __init__(self, client: NetworkClient, llm: LLM) -> None:
        self.client = client
        self.llm = llm

    def make_worksheet(self, request: str) -> Worksheet:
        """Produce a worksheet whose every answer was reached twice, separately."""
        blueprint = self.llm.ask(PROMPT.format(request=request), Blueprint)
        order = NewJob(
            kind="write-questions",
            topics=blueprint.topics or ["percentages"],
            difficulties=blueprint.difficulties,
        )
        writing, agreed, doubtful = self._write_and_solve(order)
        if doubtful:
            again = order.model_copy(
                update={
                    "difficulties": [question.difficulty for question in doubtful],
                    "retry_of": writing.job_id,
                }
            )
            try:
                _, replacements, doubtful = self._write_and_solve(again)
            except NoPartnerError:
                replacements = []
            used = {question.text for question in agreed}
            agreed += [question for question in replacements if question.text not in used]
        agreed.sort(key=lambda question: EASIEST_FIRST.index(question.difficulty))
        return Worksheet(title=blueprint.title, questions=agreed, needs_person=doubtful)

    def _write_and_solve(self, order: NewJob) -> tuple[Job, list[Question], list[Question]]:
        """Return the writing job, the questions both agents agree on, and the rest."""
        writing = self._get_done(order)
        questions = WriteResult.model_validate(writing.result).questions
        solving = self._get_done(
            NewJob(
                kind="solve-questions",
                topics=order.topics,
                questions=[question.text for question in questions],
                source_job_id=writing.job_id,
            )
        )
        wrong = set(solving.mismatches)
        self._review_writer(writing, len(wrong))
        self._review_checker(solving)
        agreed = [question for position, question in enumerate(questions) if position not in wrong]
        doubtful = [question for position, question in enumerate(questions) if position in wrong]
        return writing, agreed, doubtful

    def _get_done(self, new: NewJob) -> Job:
        """Find a partner and wait for checked work, trying the next one if it fails."""
        for _ in range(config.MAX_ATTEMPTS_PER_JOB):
            job = self.client.post_job(new)
            best = next(iter(self.client.find_candidates(job.job_id)), None)
            if best is None or not best.eligible:
                self.client.cancel(job.job_id, "nobody can take this job")
                raise NoPartnerError(f"nobody can take the {new.kind} job")
            self.client.hire(job.job_id, best.agent_id)
            job = self._wait_for(job.job_id)
            if job.status in {JobStatus.PASSED, JobStatus.DISPUTED}:
                return job
            if job.status is JobStatus.FAILED:
                self.client.review(job.job_id, 1, f"failed the checks: {job.problems[0]}")
            new = new.model_copy(update={"retry_of": job.job_id})
        raise NoPartnerError(f"the {new.kind} job failed {config.MAX_ATTEMPTS_PER_JOB} times")

    def _wait_for(self, job_id: str) -> Job:
        deadline = time.monotonic() + config.JOB_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            job = self.client.get_job(job_id)
            if job.status in FINISHED_STATUSES or job.status is JobStatus.CANCELLED:
                return job
            time.sleep(config.POLL_SECONDS)
        self.client.cancel(job_id, "took too long")
        return self.client.get_job(job_id)

    def _review_writer(self, job: Job, doubtful: int) -> None:
        if doubtful:
            self.client.review(job.job_id, 2, f"{doubtful} answers could not be confirmed")
        else:
            self.client.review(job.job_id, 5, "every answer was confirmed separately")

    def _review_checker(self, job: Job) -> None:
        if job.status is JobStatus.DISPUTED:
            self.client.review(job.job_id, 2, "disagreed with most of the answer key")
        else:
            self.client.review(job.job_id, 5, "solved every question")
