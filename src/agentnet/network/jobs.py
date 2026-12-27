"""The life of a job: posted, offered, accepted, checked, reviewed."""

import secrets

from agentnet.errors import Refused
from agentnet.models import (
    FINISHED_STATUSES,
    OPEN_STATUSES,
    AgentProfile,
    Candidate,
    CheckResult,
    Job,
    JobStatus,
    NewJob,
    Permission,
    Progress,
    Review,
    WriteResult,
)
from agentnet.network import audit, probes
from agentnet.network.checks import check_work, compare_answers
from agentnet.network.discovery import rank_candidates
from agentnet.network.reputation import current_scores, evidence_weight
from agentnet.network.store import Store


def require(agent: AgentProfile, permission: Permission) -> None:
    if permission not in agent.permissions:
        raise Refused(403, f"{agent.name} does not have the {permission} permission")


def get_job(store: Store, job_id: str, party: AgentProfile) -> Job:
    """Return a job, but only to the two agents it concerns."""
    job = store.job(job_id)
    if job is None or party.agent_id not in (job.requester_id, job.worker_id):
        raise Refused(404, "there is no such job for this agent")
    return job


def post_job(store: Store, requester: AgentProfile, new: NewJob) -> Job:
    require(requester, Permission.POST_JOB)
    if not (new.difficulties if new.kind == "write-questions" else new.questions):
        raise Refused(422, "the job does not say what to do")
    if new.source_job_id:
        source = get_job(store, new.source_job_id, requester)
        if new.questions != [question.text for question in _written_questions(source)]:
            raise Refused(422, "the questions are not the ones from the source job")
    if new.retry_of:
        get_job(store, new.retry_of, requester)
    job = Job(
        **new.model_dump(), job_id=f"job-{secrets.token_hex(6)}", requester_id=requester.agent_id
    )
    store.save_job(job)
    audit.record(
        store, requester.agent_id, "job_posted", f"needs someone to {job.kind}", job_id=job.job_id
    )
    return job


def find_candidates(store: Store, requester: AgentProfile, job_id: str) -> list[Candidate]:
    """Rank everyone for the job, taking into account who already tried the same work."""
    job = get_job(store, job_id, requester)
    earlier = _earlier_attempts(store, job)
    return rank_candidates(
        job,
        requester,
        store.agents(),
        current_scores(store),
        busy={
            other.worker_id
            for other in store.jobs()
            if other.worker_id and other.status in OPEN_STATUSES
        },
        failed_before={old.worker_id for old in earlier if old.status is JobStatus.FAILED},
        disputed_before={old.worker_id for old in earlier if old.status is JobStatus.DISPUTED},
    )


def hire(store: Store, requester: AgentProfile, job_id: str, worker_id: str) -> Job:
    """Offer the job to a worker that discovery finds eligible right now."""
    job = get_job(store, job_id, requester)
    _expect(job, JobStatus.POSTED)
    candidates = find_candidates(store, requester, job_id)
    chosen = next((one for one in candidates if one.agent_id == worker_id and one.eligible), None)
    if chosen is None:
        raise Refused(409, "that agent cannot take this job")
    job = _update(store, job, status=JobStatus.OFFERED, worker_id=worker_id)
    audit.record(
        store,
        requester.agent_id,
        "partner_chosen",
        f"{chosen.name}: {chosen.reason}",
        job_id=job_id,
        candidates=[candidate.model_dump() for candidate in candidates],
    )
    return job


def next_offer(store: Store, worker: AgentProfile) -> Job | None:
    offers = (job for job in store.jobs() if job.worker_id == worker.agent_id)
    return next((job for job in offers if job.status is JobStatus.OFFERED), None)


def accept(store: Store, worker: AgentProfile, job_id: str) -> Job:
    require(worker, Permission.ACCEPT_JOB)
    job = _get_as_worker(store, job_id, worker)
    _expect(job, JobStatus.OFFERED)
    job = _update(store, job, status=JobStatus.ACCEPTED)
    audit.record(store, worker.agent_id, "job_accepted", "took the offer", job_id=job_id)
    return job


def report_progress(store: Store, agent: AgentProfile, progress: Progress) -> None:
    """Note what an agent is doing on an open job, so that a person can follow it."""
    job = get_job(store, progress.job_id, agent)
    if job.status not in OPEN_STATUSES:
        raise Refused(409, f"the job is already {job.status}")
    audit.record(
        store,
        agent.agent_id,
        "progress",
        progress.message,
        job_id=job.job_id,
        problem=progress.problem,
    )


def cancel(store: Store, agent: AgentProfile, job_id: str, reason: str) -> Job:
    """Let either side give up on an open job. Nobody's score changes."""
    job = get_job(store, job_id, agent)
    if job.status not in OPEN_STATUSES:
        raise Refused(409, f"the job is already {job.status}")
    job = _update(store, job, status=JobStatus.CANCELLED)
    audit.record(store, agent.agent_id, "job_cancelled", reason, job_id=job_id)
    return job


def submit_result(store: Store, worker: AgentProfile, job_id: str, result: dict) -> CheckResult:
    """Check the work, record the outcome, and raise a dispute if a solver disagrees."""
    job = _get_as_worker(store, job_id, worker)
    _expect(job, JobStatus.ACCEPTED)
    check = check_work(job, result)
    if job.is_probe:
        return _finish_probe(store, worker, job, result, check)

    status = JobStatus.PASSED if check.passed else JobStatus.FAILED
    job = _update(store, job, status=status, result=result, problems=check.problems)
    audit.record(
        store,
        audit.NETWORK,
        "work_checked",
        "passed every check" if check.passed else "; ".join(check.problems),
        job_id=job_id,
        worker_id=worker.agent_id,
        passed=check.passed,
        weight=_weight(store, job, judge_id=job.requester_id, subject_id=worker.agent_id),
    )
    if check.passed and job.source_job_id:
        _compare_with_key(store, job)
    return check


def _compare_with_key(store: Store, solving: Job) -> None:
    """Hold back credit where writer and solver disagree, since either could be wrong."""
    source = store.job(solving.source_job_id)
    key = [question.answer for question in _written_questions(source)]
    mismatches = compare_answers(key, solving.result["answers"])
    if not mismatches:
        return
    solving = _update(store, solving, mismatches=mismatches)
    numbers = ", ".join(str(position + 1) for position in mismatches)
    reason = f"the solver got a different answer to question {numbers}"
    if source.status is JobStatus.PASSED:
        _dispute(store, source, reason)
    if len(mismatches) > len(key) / 2:
        _dispute(store, solving, f"{reason}, which is more than half")


def _dispute(store: Store, job: Job, reason: str) -> None:
    _update(store, job, status=JobStatus.DISPUTED)
    audit.record(
        store,
        audit.NETWORK,
        "work_disputed",
        f"{reason}; a person must decide",
        job_id=job.job_id,
        worker_id=job.worker_id,
    )


def _finish_probe(
    store: Store, worker: AgentProfile, job: Job, result: dict, check: CheckResult
) -> CheckResult:
    if check.passed:
        problems = probes.find_problems(job, result["answers"])
        check = CheckResult(passed=not problems, problems=problems)
    status = JobStatus.PASSED if check.passed else JobStatus.FAILED
    _update(store, job, status=status, result=result, problems=check.problems)
    audit.record(
        store,
        audit.NETWORK,
        "probe_checked",
        "passed a surprise check" if check.passed else "; ".join(check.problems),
        job_id=job.job_id,
        worker_id=worker.agent_id,
        passed=check.passed,
    )
    return check


def send_probe(store: Store, worker: AgentProfile) -> Job:
    """Offer a surprise check that looks like a normal job from a normal requester."""
    if "solve-questions" not in worker.skills:
        raise Refused(409, "surprise checks only exist for agents that solve questions")
    if any(
        job.worker_id == worker.agent_id and job.status in OPEN_STATUSES for job in store.jobs()
    ):
        raise Refused(409, f"{worker.name} is busy")
    requester = next(
        (
            agent
            for agent in store.agents()
            if Permission.POST_JOB in agent.permissions and agent.owner != worker.owner
        ),
        None,
    )
    if requester is None:
        raise Refused(409, "no other agent posts jobs, so the check would stand out")
    job = Job(
        job_id=f"job-{secrets.token_hex(6)}",
        kind="solve-questions",
        topics=["percentages"],
        questions=probes.choose_questions(),
        requester_id=requester.agent_id,
        worker_id=worker.agent_id,
        status=JobStatus.OFFERED,
        is_probe=True,
    )
    store.save_job(job)
    audit.record(
        store,
        audit.NETWORK,
        "probe_sent",
        f"surprise check, shown to the agent as a job from {requester.name}",
        job_id=job.job_id,
        worker_id=worker.agent_id,
    )
    return job


def add_review(store: Store, reviewer: AgentProfile, review: Review) -> None:
    """Record a review, or record why it was refused."""
    try:
        _add_review(store, reviewer, review)
    except Refused as refusal:
        reason = f"{reviewer.name}'s review: {refusal.reason}"
        audit.record(store, audit.NETWORK, "review_refused", reason, reviewer_id=reviewer.agent_id)
        raise


def _add_review(store: Store, reviewer: AgentProfile, review: Review) -> None:
    """Accept one review per side, and only for a finished job they shared."""
    require(reviewer, Permission.REVIEW)
    job = get_job(store, review.job_id, reviewer)
    if job.status not in FINISHED_STATUSES:
        raise Refused(409, "the job is not finished")
    if job.is_probe:
        return  # Accepted quietly: a refusal would reveal the surprise check.
    if not store.add_review(reviewer.agent_id, review):
        raise Refused(409, "this agent has already reviewed this job")
    is_worker = reviewer.agent_id == job.worker_id
    subject_id = job.requester_id if is_worker else job.worker_id
    weight = _weight(store, job, judge_id=reviewer.agent_id, subject_id=subject_id)
    audit.record(
        store,
        reviewer.agent_id,
        "reviewed",
        review.comment or "no comment",
        job_id=job.job_id,
        subject_id=subject_id,
        rating=review.rating,
        weight=weight,
    )


def worker_view(job: Job) -> dict:
    """What a worker may see. Hides anything that would reveal a surprise check."""
    return job.model_dump(
        mode="json", exclude={"is_probe", "source_job_id", "retry_of", "mismatches"}
    )


def _weight(store: Store, job: Job, judge_id: str, subject_id: str) -> float:
    judge, subject = store.agent(judge_id), store.agent(subject_id)
    earlier_jobs = sum(
        other.job_id != job.job_id
        and not other.is_probe
        and other.status in FINISHED_STATUSES
        and {other.requester_id, other.worker_id} == {judge_id, subject_id}
        for other in store.jobs()
    )
    same_owner = judge.owner.casefold() == subject.owner.casefold()
    return evidence_weight(current_scores(store)[judge_id], same_owner, earlier_jobs)


def _earlier_attempts(store: Store, job: Job) -> list[Job]:
    attempts = []
    while job.retry_of:
        job = store.job(job.retry_of)
        attempts.append(job)
    return attempts


def _written_questions(job: Job) -> list:
    if job.kind != "write-questions" or job.status not in {JobStatus.PASSED, JobStatus.DISPUTED}:
        raise Refused(409, "the source job has no checked questions")
    return WriteResult.model_validate(job.result).questions


def _get_as_worker(store: Store, job_id: str, worker: AgentProfile) -> Job:
    job = get_job(store, job_id, worker)
    if job.worker_id != worker.agent_id:
        raise Refused(403, "only the hired agent can do that")
    return job


def _expect(job: Job, status: JobStatus) -> None:
    if job.status is not status:
        raise Refused(409, f"the job is {job.status}, not {status}")


def _update(store: Store, job: Job, **changes: object) -> Job:
    job = job.model_copy(update=changes)
    store.save_job(job)
    return job
