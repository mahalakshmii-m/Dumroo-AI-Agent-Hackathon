"""Tests for the drafts that Writer turns down before it submits its work."""

import pytest

from agentnet.agents.llm import DraftQuestion
from agentnet.agents.writer import Writer
from agentnet.models import Job

GOOD = DraftQuestion(
    text="A class has 40 pupils and 45% of them walk to school. How many walk?",
    expression="0.45 * 40",
)


class Drafts:
    """Stands in for the model: gives each draft in turn and keeps the prompts."""

    name = "drafts"

    def __init__(self, *drafts: DraftQuestion) -> None:
        self.drafts = list(drafts)
        self.prompts: list[str] = []

    def ask(self, prompt, reply_type):
        self.prompts.append(prompt)
        return self.drafts.pop(0)


class Reports:
    """Stands in for the network and keeps what Writer says it is doing."""

    def __init__(self) -> None:
        self.reports: list[tuple[str, bool]] = []

    def progress(self, job_id, message, problem=False):
        self.reports.append((message, problem))


@pytest.mark.parametrize(
    ("text", "expression", "reason"),
    [
        ("A class has 80 pupils and 25% are boys. How many girls in rupees?", "80 * 0.75", "money"),
        ("A class has 30 pupils and 25% are away. How many are present?", "30 * 0.75", "whole"),
    ],
)
def test_senseless_drafts_are_written_again(text, expression, reason):
    llm = Drafts(DraftQuestion(text=text, expression=expression), GOOD)
    job = Job(
        job_id="1",
        kind="write-questions",
        topics=["percentages"],
        difficulties=["easy"],
        requester_id="boss",
    )
    client = Reports()
    result = Writer(client=client, llm=llm).do_job(job)
    assert [question["text"] for question in result["questions"]] == [GOOD.text]
    assert reason in llm.prompts[1]
    assert client.reports[0] == ("writing question 1 of 1", False)
    assert reason in client.reports[1][0] and client.reports[1][1]
