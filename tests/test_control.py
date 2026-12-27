"""Tests for human control, disputes, surprise checks and the log."""

import sqlite3

import pytest

from agentnet.errors import Refused
from agentnet.identity import sign_request
from agentnet.models import NewJob
from agentnet.network.probes import KNOWN_ANSWERS

ORDER = NewJob(kind="write-questions", topics=["percentages"], difficulties=["easy"])
SUBTLE = {
    "text": "What is half of the 10 sweets in this jar?",
    "expression": "0.5 * 10 * 2",
    "answer": "10",
    "difficulty": "easy",
}


def accepted_job(boss, worker):
    job = boss.post_job(ORDER)
    boss.hire(job.job_id, worker.agent_id)
    worker.accept(job.job_id)
    return job.job_id


def test_stopped_agent_is_refused_and_its_late_work_rejected(network):
    boss, worker = network.join("Boss"), network.join("Worker")
    job_id = accepted_job(boss, worker)
    network.person("/control/stop", agent_id=worker.agent_id)
    with pytest.raises(Refused, match="Worker is stopped"):
        worker.submit(job_id, {"questions": [SUBTLE]})
    assert boss.get_job(job_id).status == "cancelled"

    network.person("/control/resume", agent_id=worker.agent_id)
    with pytest.raises(Refused, match="the job is cancelled"):
        worker.submit(job_id, {"questions": [SUBTLE]})


def test_stopping_the_network_stops_everyone(network):
    boss = network.join("Boss")
    network.person("/control/stop")
    with pytest.raises(Refused, match="stopped the network"):
        boss.post_job(ORDER)
    with pytest.raises(Refused, match="stopped the network"):
        network.join("Late")
    network.person("/control/resume")
    boss.post_job(ORDER)


@pytest.mark.parametrize("path", ["/control/stop", "/control/founder", "/control/probe"])
def test_control_needs_the_operator_token(network, path):
    assert network.http.post(path, json={}).status_code == 401
    assert network.http.get("/state").status_code == 401


def dispute(network):
    boss, writer = network.join("Boss", founder=True), network.join("Writer", founder=True)
    solver = network.join("Solver", founder=True)
    job_id = accepted_job(boss, writer)
    writer.submit(job_id, {"questions": [SUBTLE]})
    solving = boss.post_job(
        NewJob(
            kind="solve-questions",
            topics=["percentages"],
            questions=[SUBTLE["text"]],
            source_job_id=job_id,
        )
    )
    boss.hire(solving.job_id, solver.agent_id)
    solver.accept(solving.job_id)
    solver.submit(solving.job_id, {"answers": ["5"]})
    return writer, job_id


@pytest.mark.parametrize("passed", [True, False])
def test_disputed_work_waits_for_a_person(network, passed):
    writer, job_id = dispute(network)
    assert network.score(writer) == 62
    path = f"/control/jobs/{job_id}/decision"
    assert network.person(path, passed=passed).is_success
    assert (network.score(writer) > 62) == passed
    assert network.person(path, passed=passed).status_code == (409 if passed else 200)


def test_surprise_check_looks_like_a_normal_job(network):
    boss, solver = network.join("Boss"), network.join("Solver")
    network.person("/control/probe", agent_id=solver.agent_id)
    seen = network.http.get(
        "/inbox", headers=sign_request(solver._key, solver.agent_id, "GET", "/inbox", b"")
    ).json()
    assert seen["requester_id"] == boss.agent_id
    assert not {"is_probe", "source_job_id", "mismatches", "retry_of"} & seen.keys()
    solver.accept(seen["job_id"])
    answers = [KNOWN_ANSWERS[text] for text in seen["questions"]]
    assert solver.submit(seen["job_id"], {"answers": answers}).passed
    solver.review(seen["job_id"], 5, "")
    assert (network.score(solver), network.score(boss)) == (33, 25)


def test_edited_log_entry_is_detected(network):
    network.join("One")
    network.join("Two")
    assert network.state()["broken_log_entry"] is None
    with sqlite3.connect(network.db_path) as db:
        db.execute("UPDATE log SET entry = replace(entry, 'One', 'Eve') WHERE number = 1")
    assert network.state()["broken_log_entry"] == 1
