"""Tests for trust scores."""

import pytest

from agentnet.errors import Refused
from agentnet.models import NewJob
from agentnet.network.reputation import evidence_weight, score


def test_starting_scores(network):
    assert network.score(network.join("New")) == 25
    assert network.score(network.join("Founder", founder=True)) == 62


def test_new_accounts_and_same_owner_count_for_nothing():
    assert evidence_weight(25, same_owner=False, earlier_jobs=0) == 0
    assert evidence_weight(90, same_owner=True, earlier_jobs=0) == 0


def test_repeat_jobs_with_one_partner_count_less():
    weights = [evidence_weight(60, same_owner=False, earlier_jobs=n) for n in range(3)]
    assert weights == pytest.approx([0.6, 0.3, 0.2])


def test_good_work_raises_and_bad_work_lowers(network, do_job):
    boss = network.join("Boss", founder=True)
    good, bad = network.join("Good"), network.join("Bad", founder=True)
    do_job(boss, good)
    do_job(boss, bad, answer="6")
    assert network.score(good) > 25
    assert network.score(bad) < 50


def test_praise_from_new_accounts_changes_nothing(network, do_job):
    worker = network.join("Worker")
    for number in range(10):
        fan = network.join(f"Fan {number}")
        fan.review(do_job(fan, worker), 5, "the best")
    assert network.score(worker) == 25


def test_new_accounts_cannot_drag_a_rival_down(network, do_job):
    rival = network.join("Rival", founder=True)
    enemy = network.join("Enemy")
    enemy.review(do_job(enemy, rival, answer="6"), 1, "terrible")
    assert network.score(rival) == 62


def test_review_needs_a_finished_shared_job_and_happens_once(network, do_job):
    boss, worker, stranger = (network.join(name) for name in ("Boss", "Worker", "Stranger"))
    unfinished = boss.post_job(
        NewJob(kind="write-questions", topics=["tax"], difficulties=["easy"])
    )
    with pytest.raises(Refused, match="not finished"):
        boss.review(unfinished.job_id, 5, "")
    job_id = do_job(boss, worker)
    with pytest.raises(Refused, match="no such job"):
        stranger.review(job_id, 5, "")
    boss.review(job_id, 5, "")
    with pytest.raises(Refused, match="already reviewed"):
        boss.review(job_id, 5, "")


def test_impersonation_penalty_gives_the_planned_score():
    assert score(good=0, bad=10) == 7
