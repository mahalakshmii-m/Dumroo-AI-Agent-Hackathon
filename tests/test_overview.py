"""Tests for live progress, score history, run logs and the evidence for the brief."""

import httpx
import pytest

from agentnet import config, verify
from agentnet.agents.llm import ScriptedLLM
from agentnet.agents.writer import Writer
from agentnet.attacks import bad_work, fake_reviews, impersonation
from agentnet.cli import main
from agentnet.config import Settings
from agentnet.errors import Refused
from agentnet.models import Job, NewJob
from agentnet.network import evidence
from agentnet.network.reputation import replay
from agentnet.scenarios import stop_check, surprise_check, teamwork
from agentnet.scenarios.runtime import Runtime

ORDER = NewJob(kind="write-questions", topics=["percentages"], difficulties=["easy"])


def activity(network, client):
    agents = network.state()["agents"]
    return next(one["activity"] for one in agents if one["agent_id"] == client.agent_id)


def points(state):
    return {point["key"]: point["status"] for point in state["brief"]}


def test_progress_shows_what_an_agent_is_doing_until_the_job_ends(network):
    boss, worker, stranger = (network.join(name) for name in ("Boss", "Worker", "Stranger"))
    job_id = boss.post_job(ORDER).job_id
    assert activity(network, boss) == "finding a partner to write questions"
    boss.hire(job_id, worker.agent_id)
    worker.accept(job_id)
    assert activity(network, worker) == "starting to write questions"
    worker.progress(job_id, "writing question 1 of 1")
    assert activity(network, worker) == "writing question 1 of 1"
    assert activity(network, boss) == "waiting for Worker to write questions"
    assert activity(network, stranger) is None

    with pytest.raises(Refused, match="no such job"):
        stranger.progress(job_id, "listening in")
    boss.cancel(job_id, "changed my mind")
    assert activity(network, worker) is None
    with pytest.raises(Refused, match="already cancelled"):
        worker.progress(job_id, "still going")


@pytest.mark.parametrize(
    ("failure", "stops"),
    [
        (Refused(409, "the job is cancelled"), False),
        (httpx.ReadTimeout("slow"), False),
        (Refused(403, "Writer is stopped"), True),
    ],
)
def test_failed_progress_report_only_matters_when_the_agent_is_stopped(failure, stops):
    class BrokenClient:
        def progress(self, *args):
            raise failure

    job = Job(job_id="1", requester_id="boss", **ORDER.model_dump())
    writer = Writer(client=BrokenClient(), llm=None)
    if stops:
        with pytest.raises(Refused):
            writer.report(job, "writing")
    else:
        writer.report(job, "writing")


@pytest.mark.parametrize(
    "scenario",
    [
        teamwork.run,
        lambda runtime: bad_work.run(runtime, "wrong"),
        lambda runtime: bad_work.run(runtime, "subtle"),
        impersonation.run,
        fake_reviews.run,
        surprise_check.run,
    ],
)
def test_score_changes_always_end_at_the_current_score(runtime, scenario):
    scenario(runtime)
    for job in runtime.state()["jobs"]:
        if job["status"] == "disputed":
            runtime.person(f"/control/jobs/{job['job_id']}/decision", passed=False)
    state = runtime.state()
    scores = replay(state["log"])
    for agent in state["agents"]:
        steps = agent["score_changes"]
        assert steps[0]["before"] is None
        assert all(a["after"] == b["before"] for a, b in zip(steps, steps[1:], strict=False))
        assert steps[-1]["after"] == scores[agent["agent_id"]] == agent["score"]
        assert all(step["reason"] for step in steps)


def test_run_is_published_only_by_the_person(network, runtime):
    info = runtime.info.model_dump(mode="json")
    assert network.http.post("/control/result", json=info).status_code == 401
    assert network.state()["run"] is None
    runtime.finish(note="done")
    run = runtime.state()["run"]
    assert (run["status"], run["note"], run["model"]) == (
        "finished",
        "done",
        "fixed replies (no AI model)",
    )


def test_run_log_has_every_entry_marks_problems_and_hides_the_token(runtime, capsys):
    bad_work.run(runtime, "wrong")
    lines = (runtime.dir / "run.log").read_text().splitlines()
    assert len(lines) == len(runtime.state()["log"])
    assert any("PROBLEM" in line and "but 0.45 * 40 is 18" in line for line in lines)
    assert any("ok " in line and "writing question 3 of 6" in line for line in lines)
    assert runtime.token not in "\n".join(lines)
    assert "writing question 3 of 6" in capsys.readouterr().out


def test_refused_reviews_and_stopped_agents_are_logged(network):
    fan = network.join("Fan")
    with pytest.raises(Refused):
        fan.review("no-such-job", 5, "great")
    network.person("/control/stop", agent_id=fan.agent_id)
    with pytest.raises(Refused):
        fan.post_job(ORDER)
    problems = [entry["action"] for entry in network.state()["log"] if entry["is_problem"]]
    assert problems == ["review_refused", "agent_stopped", "request_refused"]


# Evidence


def test_nothing_is_shown_before_it_happens(network):
    assert set(points(network.state()).values()) == {"not shown"}


def test_a_demo_proves_teamwork_but_no_attack(runtime):
    teamwork.run(runtime)
    shown = {key for key, status in points(runtime.state()).items() if status == "shown"}
    assert shown == {"profiles", "discovery", "teamwork"}


def test_a_report_cannot_hide_an_attack_that_got_through(runtime):
    """The evidence comes from the log and the jobs, so a false report is not enough."""
    report = bad_work.run(runtime, "subtle")
    runtime.finish(report=report.model_copy(update={"got_through": False}))
    assert points(runtime.state())["bad-work"] == "shown"
    disputed = [job for job in runtime.state()["jobs"] if job["status"] == "disputed"]
    path = f"/control/jobs/{disputed[0]['job_id']}/decision"
    runtime.person(path, passed=False)
    point = next(one for one in runtime.state()["brief"] if one["key"] == "bad-work")
    assert "A person decided it was bad. Slacker 62 → 44" in point["evidence"]
    runtime.person(path, passed=True)
    assert points(runtime.state())["bad-work"] == "failed"


def test_human_control_fails_if_a_stopped_agent_still_acts(tmp_path):
    with Runtime(tmp_path, "test", ScriptedLLM(delay=0.2)) as runtime:
        stop_check.run(runtime)
        state = runtime.state()
    assert points(state)["control"] == "shown"
    stop = next(entry for entry in state["log"] if entry["action"] == "agent_stopped")
    late = {
        "number": state["log"][-1]["number"] + 1,
        "actor_id": stop["details"]["agent_id"],
        "action": "progress",
        "reason": "still here",
        "details": {},
    }
    state["log"].append(late)
    control = next(one for one in evidence.collect(state) if one["key"] == "control")
    assert control["status"] == "failed"


# The verify command


def test_verify_passes_and_saves_its_table(tmp_path, capsys):
    assert verify.run(Settings(llm="scripted", data_dir=tmp_path))
    table = next(tmp_path.glob("verify-*.txt")).read_text()
    assert "11 of 11 passed" in table and "fixed replies" in table
    assert table in capsys.readouterr().out


def test_verify_fails_when_an_attack_gets_through(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGENTNET_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "MIN_SCORE_TO_INFLUENCE", 0)
    monkeypatch.setattr(verify, "RUNS", [run for run in verify.RUNS if "fake" in run[0]])
    assert main(["verify", "--llm", "scripted"]) == 1
    assert "FAIL  Attack: fake reviews" in capsys.readouterr().out


def test_verify_reports_a_crash_as_a_failure(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(verify, "RUNS", verify.RUNS[:1])
    settings = Settings(llm="ollama", ollama_url="http://127.0.0.1:9", data_dir=tmp_path)
    assert not verify.run(settings)
    assert "Cannot reach Ollama" in capsys.readouterr().out


def test_dashboard_files_are_served(network):
    page = network.http.get("/").text
    for name in ("style.css", "app.js"):
        assert f"/static/{name}" in page
        assert network.http.get(f"/static/{name}").is_success
