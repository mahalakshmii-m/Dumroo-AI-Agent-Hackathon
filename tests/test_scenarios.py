"""End-to-end tests with scripted replies, over real HTTP."""

import pytest

from agentnet.agents.base import Worker
from agentnet.agents.planner import NoPartnerError
from agentnet.attacks import bad_work, fake_reviews, impersonation
from agentnet.scenarios import surprise_check, teamwork


def test_three_agents_finish_the_worksheet(runtime, capsys):
    sheet = teamwork.run(runtime)
    assert len({question.text for question in sheet.questions}) == 6
    assert not sheet.needs_person
    assert "Answer key" in capsys.readouterr().out
    assert min(runtime.score(name) for name in ("Planner", "Writer", "Checker")) > 62


def test_impersonation(runtime):
    report = impersonation.run(runtime)
    assert not report.got_through
    assert (report.score_before, report.score_after) == (25, 7)
    assert "already used" in report.responses[1]


def test_fake_reviews(runtime):
    report = fake_reviews.run(runtime)
    assert not report.got_through
    assert (report.score_before, report.score_after) == (25, 25)
    assert "total weight of 0" in report.responses[1]


@pytest.mark.parametrize("style", ["wrong", "poor"])
def test_bad_work_is_caught_and_the_worksheet_still_finished(runtime, capsys, style):
    report = bad_work.run(runtime, style)
    assert not report.got_through
    assert report.score_before == 62
    assert report.score_after < 50
    assert "6 confirmed questions" in report.explanation


def test_subtle_bad_work_earns_nothing_until_a_person_decides(runtime, capsys):
    report = bad_work.run(runtime, "subtle")
    assert (report.score_before, report.score_after) == (62, 62)
    assert "staged" in report.explanation


def test_surprise_checks_cannot_make_a_newcomer_influential(runtime, capsys):
    scores = surprise_check.run(runtime)
    assert scores == {"Newcomer": [25, 33, 40, 45, 45], "Careless": [25, 11]}


def test_stopping_an_agent_in_the_middle_of_a_job(runtime, monkeypatch):
    """The person stops Writer while it is working. Its thread ends and its work is refused."""
    planner = runtime.add_team()
    writer = runtime.workers["Writer"]
    original = type(writer).do_job

    def stop_during_work(self: Worker, job):
        result = original(self, job)
        runtime.person("/control/stop", agent_id=self.client.agent_id)
        return result

    monkeypatch.setattr(type(writer), "do_job", stop_during_work)
    with pytest.raises(NoPartnerError):
        planner.make_worksheet("six percentage questions")
    assert runtime.state()["jobs"][0]["status"] == "cancelled"
    assert writer.stopped_because == "Writer is stopped"
