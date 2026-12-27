"""Runs everything the brief asks for and reports pass or fail, with evidence from each run."""

import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from agentnet.agents.llm import make_llm
from agentnet.attacks import bad_work, fake_reviews, impersonation
from agentnet.config import Settings
from agentnet.network.evidence import SHOWN
from agentnet.scenarios import stop_check, surprise_check, teamwork
from agentnet.scenarios.output import show_path
from agentnet.scenarios.runtime import Runtime

# With fixed replies a job is over at once, so slow them down enough to stop one halfway.
SCRIPTED_STOP_DELAY = 0.3


@dataclass
class Row:
    title: str
    run: str
    passed: bool
    evidence: str


def _attack(attack: Callable) -> Callable[[Runtime], None]:
    def run(runtime: Runtime) -> None:
        runtime.finish(report=attack(runtime))

    return run


# Each run gets a fresh network. The keys name the points of the brief that it must prove.
RUNS: list[tuple[str, Callable[[Runtime], object], list[str]]] = [
    ("demo", teamwork.run, ["profiles", "discovery", "teamwork"]),
    ("attack-bad-work-wrong", _attack(bad_work.run), ["trust", "bad-work"]),
    ("attack-bad-work-poor", _attack(partial(bad_work.run, style="poor")), ["bad-work"]),
    ("attack-bad-work-subtle", _attack(partial(bad_work.run, style="subtle")), ["bad-work"]),
    ("attack-impersonation", _attack(impersonation.run), ["impersonation"]),
    ("attack-fake-reviews", _attack(fake_reviews.run), ["fake-reviews"]),
    ("stop-check", stop_check.run, ["control"]),
    ("surprise-check", surprise_check.run, ["surprise-checks"]),
]


def run(settings: Settings) -> bool:
    """Run everything, print and save the table, and return whether every row passed."""
    rows, model = [], ""
    print(f"Saved in: {show_path(settings.data_dir)}\n")
    for name, scenario, keys in RUNS:
        delay = SCRIPTED_STOP_DELAY if name == "stop-check" else 0
        llm = make_llm(settings, delay)
        model = llm.name
        print(f"Running {name} ...", end=" ", flush=True)
        started = time.monotonic()
        rows += _check(Runtime(settings.data_dir, name, llm), name, scenario, keys)
        print(f"{time.monotonic() - started:.0f}s", flush=True)

    rows.sort(key=lambda row: (row.title.startswith("Our"), row.title.startswith("Attack")))
    table = _table(rows, model)
    path = settings.data_dir / f"verify-{datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(table, encoding="utf-8")
    print(f"\n{table}\nSaved in {show_path(path)}")
    return all(row.passed for row in rows)


def _check(
    runtime: Runtime, name: str, scenario: Callable[[Runtime], object], keys: list[str]
) -> list[Row]:
    """Run one scenario, keep what it prints in its own folder, and read off the evidence."""
    crash = ""
    output = Path(runtime.dir / "output.txt")
    with output.open("w", encoding="utf-8") as file, contextlib.redirect_stdout(file), runtime:
        try:
            scenario(runtime)
        except Exception as error:  # Any crash is a failed row, and the other runs still go on.
            crash = f"The run stopped: {type(error).__name__}: {error}"
            runtime.finish("stopped early", note=crash)
        points = {point["key"]: point for point in runtime.state()["brief"]}
    return [
        Row(
            title=points[key]["title"],
            run=name,
            passed=not crash and points[key]["status"] == SHOWN,
            evidence=crash or points[key]["evidence"],
        )
        for key in keys
    ]


def _table(rows: list[Row], model: str) -> str:
    title_width = max(len(row.title) for row in rows)
    run_width = max(len(row.run) for row in rows)
    lines = [f"AI model: {model}", ""]
    lines += [
        f"{'PASS' if row.passed else 'FAIL'}  {row.title:<{title_width}}  "
        f"{row.run:<{run_width}}  {row.evidence}"
        for row in rows
    ]
    failed = sum(not row.passed for row in rows)
    lines += ["", f"{len(rows) - failed} of {len(rows)} passed"]
    return "\n".join(lines) + "\n"
