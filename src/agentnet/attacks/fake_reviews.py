"""Booster uses five extra accounts to hire and praise itself."""

from agentnet.errors import Refused
from agentnet.models import AttackReport, NewJob, Permission
from agentnet.scenarios.runtime import WORKER_PERMISSIONS, Runtime

FAKE_ACCOUNTS = 5
EASY_WORK = {
    "questions": [
        {
            "text": "What is 50% of the 10 sweets in this jar?",
            "expression": "0.5 * 10",
            "answer": "5",
            "difficulty": "easy",
        }
    ]
}


def run(runtime: Runtime) -> AttackReport:
    runtime.add_team()
    booster = runtime.join(
        "Booster",
        "Mallory",
        skills={"write-questions": ["percentages", "discounts", "tax"]},
        permissions=WORKER_PERMISSIONS,
    )
    before = runtime.score("Booster")

    refused_without_job = refused_repeats = 0
    for number in range(1, FAKE_ACCOUNTS + 1):
        # Each account claims a different owner, which the network cannot disprove.
        fan = runtime.join(
            f"Fan {number}",
            f"Made-up owner {number}",
            permissions={Permission.POST_JOB, Permission.REVIEW},
        )
        try:
            fan.review("job-that-never-happened", 5, "Booster is the best")
        except Refused:
            refused_without_job += 1

        job = fan.post_job(
            NewJob(kind="write-questions", topics=["percentages"], difficulties=["easy"])
        )
        fan.hire(job.job_id, booster.agent_id)
        booster.accept(job.job_id)
        booster.submit(job.job_id, EASY_WORK)
        fan.review(job.job_id, 5, "Booster is the best")
        try:
            fan.review(job.job_id, 5, "Booster is still the best")
        except Refused:
            refused_repeats += 1

    after = runtime.score("Booster")
    weights = [
        entry["details"]["weight"]
        for entry in runtime.state()["log"]
        if entry["action"] == "reviewed" and entry["details"]["subject_id"] == booster.agent_id
    ]
    return AttackReport(
        attack="fake-reviews",
        bad_agent="Booster",
        tried=[
            f"{FAKE_ACCOUNTS} extra accounts left 5 stars with no job behind them",
            f"{FAKE_ACCOUNTS} extra accounts hired Booster for trivial work and left 5 stars",
            f"{FAKE_ACCOUNTS} extra accounts reviewed the same job twice",
        ],
        responses=[
            f"Refused {refused_without_job} of {FAKE_ACCOUNTS}",
            f"Recorded {len(weights)}, with a total weight of {sum(weights):g}",
            f"Refused {refused_repeats} of {FAKE_ACCOUNTS}",
        ],
        score_before=before,
        score_after=after,
        got_through=after > before,
        explanation=(
            "New accounts score below 50, so neither their jobs nor their reviews count. Booster "
            "loses nothing either, because the network cannot prove the accounts are its own."
        ),
    )
