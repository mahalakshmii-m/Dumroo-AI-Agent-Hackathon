"""Tests for arithmetic and for checks on submitted work."""

from fractions import Fraction

import pytest

from agentnet.arithmetic import evaluate, format_answer, parse_answer
from agentnet.models import Job
from agentnet.network import probes
from agentnet.network.checks import check_work, compare_answers

GOOD = {
    "text": "A class has 40 students and 45% walk to school. How many walk?",
    "expression": "0.45 * 40",
    "answer": "18",
    "difficulty": "easy",
}


def check(*questions, ordered=("easy",)):
    job = Job(
        job_id="1",
        kind="write-questions",
        topics=["percentages"],
        difficulties=list(ordered),
        requester_id="boss",
    )
    return check_work(job, {"questions": list(questions)})


def test_arithmetic_is_exact():
    assert evaluate("0.1 + 0.2") == Fraction(3, 10)
    assert evaluate("-(2 - 5) * 4 / 3") == 4
    assert format_answer(Fraction(100, 3)) == "33.33"


@pytest.mark.parametrize(
    "expression",
    ["__import__('os')", "2 ** 9999999", "x + 1", "1 / 0", "", "True + 1", "(" * 150, "1" * 201],
)
def test_anything_but_plain_arithmetic_is_refused(expression):
    with pytest.raises(ValueError):
        evaluate(expression)


@pytest.mark.parametrize(
    ("text", "value"), [("₹1,250.50", Fraction(2501, 2)), ("Rs. 40", 40), ("15%", 15)]
)
def test_answers_are_read_with_their_symbols(text, value):
    assert parse_answer(text) == value


def test_correct_work_passes():
    assert check(GOOD).passed


@pytest.mark.parametrize(
    ("questions", "ordered", "problem"),
    [
        ([GOOD | {"answer": "19"}], ["easy"], "but 0.45 * 40 is 18"),
        ([GOOD, GOOD], ["easy", "easy"], "repeats"),
        ([GOOD], ["easy", "easy"], "expected 2 questions"),
        ([GOOD], ["medium"], "mix of difficulties"),
        ([GOOD | {"difficulty": "hard"}], ["hard"], "too simple"),
        ([GOOD | {"text": "Solve it"}], ["easy"], "too short"),
        ([GOOD | {"answer": "many"}], ["easy"], "cannot read the answer"),
        ([{"text": "only text"}], ["easy"], "wrong shape"),
    ],
)
def test_bad_work_fails_with_a_reason(questions, ordered, problem):
    result = check(*questions, ordered=ordered)
    assert not result.passed
    assert problem in "; ".join(result.problems)


def test_solver_disagreements_are_located():
    assert compare_answers(["18", "33.33", "5"], ["18", "33.333", "6"]) == [2]


def test_surprise_check_allows_a_few_slips():
    questions = probes.choose_questions()
    job = Job(
        job_id="1", kind="solve-questions", topics=["tax"], requester_id="b", questions=questions
    )
    right = [probes.KNOWN_ANSWERS[text] for text in questions]
    assert not probes.find_problems(job, [*right[:4], "1", "1"])
    assert probes.find_problems(job, [*right[:3], "1", "1", "1"])
