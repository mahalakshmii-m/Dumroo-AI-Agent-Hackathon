"""A person stops Writer in the middle of a job, to prove that Stop works at any time."""

import threading
import time

from agentnet.agents.planner import NoPartnerError
from agentnet.scenarios.runtime import Runtime

STOP_AT = "writing question 2"


def run(runtime: Runtime) -> None:
    """Stop Writer at its second question. Nobody else can write, so the run ends early."""
    planner = runtime.add_team()
    threading.Thread(target=_stop_writer_while_it_works, args=(runtime,), daemon=True).start()
    try:
        sheet = planner.make_worksheet("six percentage questions for Class 7")
        runtime.finish(worksheet=sheet)  # The stop came too late, and the evidence says so.
    except NoPartnerError as reason:
        # Give a Writer that ignored the stop the time to show it.
        deadline = time.monotonic() + 30
        while not runtime.workers["Writer"].stopped_because and time.monotonic() < deadline:
            time.sleep(0.05)
        runtime.finish("stopped early", note=str(reason))


def _stop_writer_while_it_works(runtime: Runtime) -> None:
    while runtime.info.status == "running":
        writer = next(a for a in runtime.state()["agents"] if a["name"] == "Writer")
        if (writer["activity"] or "").startswith(STOP_AT):
            runtime.person(
                "/control/stop",
                agent_id=writer["agent_id"],
                reason="stopped in the middle of a job",
            )
            return
        time.sleep(0.05)
