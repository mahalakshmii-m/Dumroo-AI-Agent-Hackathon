"""Mimic pretends to be Writer: forged signature, replayed request, copied name."""

from collections.abc import Callable

import httpx

from agentnet.errors import Refused
from agentnet.models import AttackReport
from agentnet.scenarios.runtime import WORKER_PERMISSIONS, Runtime

SKILLS = {"write-questions": ["percentages", "discounts"]}


def run(runtime: Runtime) -> AttackReport:
    planner = runtime.add_team()

    # Mimic listens in on one of Writer's genuine requests.
    captured: list[httpx.Request] = []
    writer = runtime.workers["Writer"].client
    writer.http.event_hooks["request"].append(captured.append)
    sheet = planner.make_worksheet("six percentage questions for Class 7")
    runtime.publish(worksheet=sheet)
    writer.http.event_hooks["request"].clear()
    stolen = captured[-2]  # The last one may still be on its way.
    writer_before = runtime.score("Writer")

    mimic = runtime.join("Mimic", "Mallory", skills=SKILLS, permissions=WORKER_PERMISSIONS)
    before = runtime.score("Mimic")
    disguised = runtime.client("Mimic", agent_id=writer.agent_id)

    def replay() -> str:
        response = mimic.http.request(
            stolen.method, stolen.url, content=stolen.content, headers=stolen.headers
        )
        if response.is_success:
            return "ACCEPTED"
        return f"Refused: {response.json()['refused']}"

    def copy_name() -> str:
        second_key = runtime.client("Mimic second key")
        return _attempt(lambda: second_key.register(name="WRITER", owner="Bharat", skills=SKILLS))

    responses = [_attempt(disguised.check_inbox), replay(), copy_name()]
    writer_after = runtime.score("Writer")
    got_through = any(response == "ACCEPTED" for response in responses)
    return AttackReport(
        attack="impersonation",
        bad_agent="Mimic",
        tried=[
            "Sent a request under Writer's ID, signed with its own key",
            "Sent one of Writer's genuine requests a second time",
            'Registered a new agent named "WRITER"',
        ],
        responses=responses,
        score_before=before,
        score_after=runtime.score("Mimic"),
        got_through=got_through or writer_after != writer_before,
        explanation=(
            f"The forged request was traced to Mimic's own key, so Mimic was penalised and "
            f"suspended. Writer's score was {writer_before} before and {writer_after} after."
        ),
    )


def _attempt(action: Callable[[], object]) -> str:
    try:
        action()
    except Refused as refusal:
        return f"Refused: {refusal.reason}"
    return "ACCEPTED"
