"""Writes what happens to the terminal and to run.log, one line at a time, as it happens."""

from datetime import datetime
from pathlib import Path

from agentnet.network import audit
from agentnet.network.store import Store


class RunLog:
    """The terminal leaves out clock times, so that two runs can be compared."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def add(self, store: Store, number: int, entry: dict) -> None:
        agent = store.agent(entry["actor_id"])
        actor = agent.name if agent else entry["actor_id"]
        problem = audit.is_problem(entry)
        text = f"{actor:<9} {entry['action']:<20} {entry['reason']}"

        clock = datetime.fromisoformat(entry["time"]).astimezone().strftime("%H:%M:%S")
        with self.path.open("a", encoding="utf-8") as file:
            file.write(f"{clock}  {'PROBLEM' if problem else 'ok':<7}  {text}\n")

        lines = [f"{number:>3}{'!' if problem else ' '} {text}"]
        for candidate in entry["details"].get("candidates", []):
            mark = f"{candidate['rank_score']:.2f}" if candidate["eligible"] else "skip"
            lines.append(f"{'':>15} {mark}  {candidate['name']}: {candidate['reason']}")
        print("\n".join(lines) + "\n", end="", flush=True)
