"""Tests for the command line and the parts of the server that anyone can open."""

import pytest

from agentnet.agents.llm import Blueprint, LLMError, OllamaLLM, Solution
from agentnet.cli import main
from agentnet.config import DATA_DIR, Settings


@pytest.fixture(autouse=True)
def own_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTNET_DATA_DIR", str(tmp_path))


@pytest.mark.parametrize("path", ["/health", "/"])
def test_open_pages_answer(network, path):
    assert network.http.get(path).status_code == 200


def test_data_folder_does_not_depend_on_where_the_command_is_run(tmp_path, monkeypatch):
    assert Settings().data_dir == tmp_path  # AGENTNET_DATA_DIR still wins.
    monkeypatch.delenv("AGENTNET_DATA_DIR")
    monkeypatch.chdir(tmp_path)
    assert Settings().data_dir == DATA_DIR
    assert DATA_DIR.is_absolute() and (DATA_DIR.parent / "pyproject.toml").exists()


def test_attack_command_prints_the_report(capsys):
    assert main(["attack", "bad-work", "--llm", "scripted"]) == 0
    printed = capsys.readouterr().out
    assert "Slacker's score: 62 -> 43" in printed
    assert "Saved in: " in printed and "-attack-bad-work-wrong" in printed


def test_missing_model_is_explained(monkeypatch, capsys):
    monkeypatch.setenv("AGENTNET_OLLAMA_URL", "http://127.0.0.1:9")
    assert main(["demo"]) == 1
    assert "use --llm scripted" in capsys.readouterr().err


def test_model_reply_with_the_wrong_shape_is_retried_then_reported(monkeypatch):
    calls = []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": "not json"}}

    llm = OllamaLLM("http://127.0.0.1:9", "test")
    monkeypatch.setattr(llm._http, "post", lambda *args, **kwargs: calls.append(1) or Reply())
    with pytest.raises(LLMError, match="no usable reply"):
        llm.ask("question", Solution)
    assert len(calls) == 3


def test_endless_blank_reply_is_cut_off_and_asked_again(monkeypatch):
    """The real model sometimes writes "{" and then blank space until the request times out."""
    requests = []

    class Reply:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": self.content}}

    def post(path, json):
        requests.append(json)
        return Reply("{" + " " * 50 if len(requests) == 1 else '{"expression": "1 + 1"}')

    llm = OllamaLLM("http://127.0.0.1:9", "test")
    monkeypatch.setattr(llm._http, "post", post)
    assert llm.ask("question", Solution).expression == "1 + 1"
    assert all(request["options"]["num_predict"] > 0 for request in requests)
    llm.ask("question", Solution)
    assert len({request["options"]["seed"] for request in requests}) == len(requests) == 3


def test_plan_with_the_wrong_number_of_questions_is_rejected():
    """The real model planned three questions when the teacher asked for six."""
    plan = {"title": "Sums", "topics": ["tax"], "question_count": 6, "difficulties": ["easy"] * 3}
    with pytest.raises(ValueError, match="one difficulty for each question"):
        Blueprint.model_validate(plan)
