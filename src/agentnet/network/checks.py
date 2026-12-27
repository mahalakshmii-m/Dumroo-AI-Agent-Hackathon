"""Checks on submitted work, made by code rather than by an agent's opinion."""

import re

from pydantic import ValidationError

from agentnet.arithmetic import (
    count_operations,
    evaluate,
    format_answer,
    parse_answer,
    same_answer,
)
from agentnet.models import CheckResult, Difficulty, Job, Question, SolveResult, WriteResult

MIN_OPERATIONS: dict[Difficulty, int] = {"easy": 1, "medium": 1, "hard": 2}
MIN_WORDS = 6


def check_work(job: Job, result: dict) -> CheckResult:
    """Check a result against the job it answers."""
    try:
        if job.kind == "write-questions":
            problems = _question_problems(
                WriteResult.model_validate(result).questions, job.difficulties
            )
        else:
            problems = _answer_problems(SolveResult.model_validate(result).answers, job.questions)
    except ValidationError as error:
        problems = [f"the result has the wrong shape ({error.error_count()} errors)"]
    return CheckResult(passed=not problems, problems=problems)


def _question_problems(questions: list[Question], ordered: list[Difficulty]) -> list[str]:
    problems = []
    if len(questions) != len(ordered):
        problems.append(f"expected {len(ordered)} questions but got {len(questions)}")
    if sorted(question.difficulty for question in questions) != sorted(ordered):
        problems.append("the mix of difficulties is not what was ordered")

    seen = set()
    for number, question in enumerate(questions, start=1):
        words = re.findall(r"\w+", question.text.casefold())
        if len(words) < MIN_WORDS:
            problems.append(f"question {number} is too short to be a word problem")
        if tuple(words) in seen:
            problems.append(f"question {number} repeats an earlier one")
        seen.add(tuple(words))
        try:
            correct = evaluate(question.expression)
            if not same_answer(correct, parse_answer(question.answer)):
                problems.append(
                    f"question {number} says {question.answer}, "
                    f"but {question.expression} is {format_answer(correct)}"
                )
            if count_operations(question.expression) < MIN_OPERATIONS[question.difficulty]:
                problems.append(f"question {number} is too simple for {question.difficulty}")
        except ValueError as error:
            problems.append(f"question {number}: {error}")
    return problems


def _answer_problems(answers: list[str], questions: list[str]) -> list[str]:
    if len(answers) != len(questions):
        return [f"expected {len(questions)} answers but got {len(answers)}"]
    problems = []
    for number, answer in enumerate(answers, start=1):
        try:
            parse_answer(answer)
        except ValueError as error:
            problems.append(f"answer {number}: {error}")
    return problems


def compare_answers(key: list[str], solved: list[str]) -> list[int]:
    """Return the positions, from 0, where a solver's answer differs from the key."""
    return [
        position
        for position, (expected, given) in enumerate(zip(key, solved, strict=True))
        if not same_answer(parse_answer(expected), parse_answer(given))
    ]
