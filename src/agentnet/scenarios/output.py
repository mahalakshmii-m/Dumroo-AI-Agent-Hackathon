"""Prints results for people to read in a terminal."""

from pathlib import Path

from agentnet.models import AttackReport, Worksheet
from agentnet.scenarios.runtime import Runtime


def show_path(path: Path) -> str:
    """Shorten a path inside the current folder, and give any other path in full."""
    path = path.resolve()
    return str(path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path)


def print_worksheet(sheet: Worksheet) -> None:
    print(f"\n{sheet.title}\n{'=' * len(sheet.title)}")
    for number, question in enumerate(sheet.questions, start=1):
        print(f"{number}. [{question.difficulty}] {question.text}")
    print("\nAnswer key")
    for number, question in enumerate(sheet.questions, start=1):
        print(f"{number}. {question.answer}   ({question.expression})")
    if sheet.needs_person:
        print("\nLeft out until a person decides, because the two agents disagree")
        for question in sheet.needs_person:
            print(f"- {question.text} (key says {question.answer})")


def print_scores(runtime: Runtime) -> None:
    print("\nTrust scores")
    for agent in runtime.state()["agents"]:
        print(f"  {agent['name']:<12} {agent['score']:>3}  {agent['status']}")


def print_report(report: AttackReport) -> None:
    print(f"\nAttack: {report.attack}")
    print("  What the bad agent tried, and how the network responded")
    for tried, response in zip(report.tried, report.responses, strict=True):
        print(f"  - {tried}\n      {response}")
    print(f"  {report.bad_agent}'s score: {report.score_before} -> {report.score_after}")
    print(f"  Got through: {'YES' if report.got_through else 'no'}")
    print(f"  {report.explanation}")
