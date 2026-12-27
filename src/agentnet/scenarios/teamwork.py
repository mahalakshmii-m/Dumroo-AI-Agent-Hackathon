"""The main demo: three agents make one worksheet together."""

from agentnet.models import Worksheet
from agentnet.scenarios.output import print_scores, print_worksheet
from agentnet.scenarios.runtime import Runtime

REQUEST = "I need six percentage word problems for Class 7, from easy to hard, with an answer key."


def run(runtime: Runtime) -> Worksheet:
    """Make the worksheet. The log shows live how it is made."""
    print(f"Teacher: {REQUEST}\n")
    planner = runtime.add_team()
    sheet = planner.make_worksheet(REQUEST)
    runtime.finish(worksheet=sheet)
    print_worksheet(sheet)
    print_scores(runtime)
    return sheet
