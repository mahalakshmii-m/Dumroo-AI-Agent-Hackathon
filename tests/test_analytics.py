"""Tests for the lifecycle and for the page about every saved run."""

import json
import re
import sqlite3
import webbrowser

import pytest

from agentnet import analytics
from agentnet.agents.llm import ScriptedLLM
from agentnet.attacks import bad_work, impersonation
from agentnet.cli import main
from agentnet.models import Permission
from agentnet.network import lifecycle
from agentnet.scenarios import stop_check, surprise_check, teamwork
from agentnet.scenarios.runtime import Runtime


@pytest.fixture
def save_run(tmp_path):
    """Run a scenario to the end and return its saved folder."""

    def save(name, scenario, model=None, delay=0):
        llm = ScriptedLLM(delay=delay)
        llm.name = model or llm.name
        with Runtime(tmp_path, name, llm) as runtime:
            report = scenario(runtime)
            if name.startswith("attack-"):
                runtime.finish(report=report)
        return runtime.dir

    return save


def view(tmp_path, label="fixed replies (no AI model)"):
    data = analytics.collect(*analytics.load(tmp_path))
    return next(view for view in data["views"] if view["label"] == label)


def agent(view, name):
    return next(row for row in view["agents"] if row["name"] == name)


def reached(group):
    return [stage["reached"] for stage in group["stages"]]


def missing(group, stage):
    return next(one["missing"] for one in group["stages"] if one["stage"] == stage)


def test_totals_match_a_run_counted_by_hand(tmp_path, save_run):
    """Counted in the run.log of one `attack bad-work` run with fixed replies.

    Slacker's writing job failed, then Writer wrote and Checker solved. All three were reviewed.
    """
    save_run("attack-bad-work-wrong", bad_work.run)
    all_runs = view(tmp_path)
    assert all_runs["totals"] == {
        "runs": 1,
        "jobs": {"Attackers": 1, "Normal team": 2},
        "first_tries": {"passed": 2},
        "attacks": 1,
        "attacks_through": 0,
        "attacks_unfinished": 0,
    }
    team, attackers = all_runs["lifecycle"]
    assert (team["group"], team["total"], reached(team)) == ("Normal team", 3, [3, 2, 2, 2, 3, 3])
    assert missing(team, "Hired") == {"not allowed to take jobs": {"Planner": 1}}
    assert (attackers["total"], reached(attackers)) == (1, [1, 1, 1, 1, 1, 1])

    slacker, writer = agent(all_runs, "Slacker"), agent(all_runs, "Writer")
    assert (slacker["role"], slacker["jobs"]) == ("Attackers", {"failed": 1})
    assert (slacker["start"], slacker["end"]) == (62, 43)
    assert (writer["role"], writer["jobs"], writer["timed_jobs"]) == (
        "Normal team",
        {"passed": 1},
        1,
    )
    assert agent(all_runs, "Planner")["seconds"] is None

    (row,) = analytics.collect(*analytics.load(tmp_path))["runs"].values()
    assert row["result"] == ["The attack did not get through", "good"]
    assert (row["command"], row["problems"]) == ("attack-bad-work-wrong", 1)


def test_a_disputed_job_did_not_pass_first_time(tmp_path, save_run):
    """Counted in run.log: Writer wrote once, and Checker solved two different sets of questions."""
    save_run("attack-bad-work-subtle", lambda runtime: bad_work.run(runtime, "subtle"))
    result = view(tmp_path)
    assert result["totals"]["first_tries"] == {"passed": 3}
    assert agent(result, "Slacker")["jobs"] == {"disputed": 1}
    (state,) = analytics.load(tmp_path)[0].values()
    assert analytics._first_result(state["jobs"][0], state["log"]) == "disputed"


def test_stopped_suspended_and_checked_agents_are_explained(tmp_path, save_run):
    save_run("stop-check", stop_check.run, delay=0.2)
    save_run("attack-impersonation", impersonation.run)
    save_run("surprise-check", surprise_check.run)
    team, attackers, others = view(tmp_path)["lifecycle"]
    assert team["ended"] == {"stopped": {"Writer": 1}}
    assert missing(team, "Work checked") == {"stopped first": {"Writer": 1}}
    assert attackers["ended"] == {"suspended": {"Mimic": 1}}
    assert missing(others, "Reviewed") == {
        "surprise checks get no review": {"Newcomer": 1, "Careless": 1}
    }


def test_models_are_never_added_together(tmp_path, save_run):
    save_run("demo", teamwork.run)
    save_run("demo", teamwork.run, model="some-model (local)")
    data = analytics.collect(*analytics.load(tmp_path))
    groups = [(one["label"], len(one["runs"])) for one in data["views"] if one["is_group"]]
    assert groups == [("some-model (local)", 1), ("fixed replies (no AI model)", 1)]
    assert sum(not one["is_group"] for one in data["views"]) == 2


def test_an_attack_that_got_through_is_shown_even_if_its_report_denies_it(tmp_path):
    with Runtime(tmp_path, "attack-bad-work-subtle", ScriptedLLM()) as runtime:
        runtime.finish(report=bad_work.run(runtime, "subtle"))
        job = next(job for job in runtime.state()["jobs"] if job["status"] == "disputed")
        runtime.person(f"/control/jobs/{job['job_id']}/decision", passed=True)
    assert view(tmp_path)["totals"]["attacks_through"] == 1


def test_unreadable_runs_are_named_and_saved_runs_are_not_changed(tmp_path, save_run):
    good, old, damaged = (save_run("demo", teamwork.run) for _ in range(3))
    with sqlite3.connect(old / "network.db") as db:
        db.execute("DROP TABLE run")
    db.close()
    (damaged / "network.db").write_text("this is not a database")
    before = (good / "network.db").read_bytes()
    states, skipped = analytics.load(tmp_path)
    assert list(states) == [good.name]
    assert {one["run"]: one["reason"] for one in skipped} == {
        old.name: "saved by an older version",
        damaged.name: "damaged (DatabaseError)",
    }
    assert (good / "network.db").read_bytes() == before


def test_page_holds_no_secrets_and_agent_text_cannot_end_its_script(tmp_path):
    evil = "</script><script>alert(1)</script>"
    with Runtime(tmp_path, "demo", ScriptedLLM()) as runtime:
        runtime.join("Bad", evil, permissions={Permission.REVIEW})
        runtime.finish(note=evil)
        # A model's name is shown on the page, so it is the way in to test.
        runtime.publish(model=evil)
        token = runtime.token
    path, read, skipped = analytics.write_page(tmp_path)
    page = path.read_text()
    assert (read, skipped) == (1, 0)
    assert evil not in page and "[[" not in page
    assert token not in page and str(tmp_path) not in page
    data = json.loads(re.search(r'application/json">(.*?)</script>', page, re.S)[1])
    assert data["views"][0]["label"] == evil


def test_command_prints_the_path_and_opens_the_page_only_if_asked(tmp_path, monkeypatch, capsys):
    opened = []
    monkeypatch.setenv("AGENTNET_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(webbrowser, "open", opened.append)
    assert main(["analytics", "--no-open"]) == 0
    assert "Read 0 runs" in capsys.readouterr().out and not opened
    assert main(["analytics"]) == 0
    assert opened == [(tmp_path / "analytics.html").resolve().as_uri()]


def test_live_dashboard_uses_the_same_lifecycle(runtime):
    assert runtime.state()["lifecycle"] == []
    teamwork.run(runtime)
    state = runtime.state()
    assert state["lifecycle"] == lifecycle.collect([state])
    assert reached(state["lifecycle"][0]) == [3, 2, 2, 2, 3, 3]
