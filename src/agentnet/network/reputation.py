"""Trust scores, rebuilt from the log. Weights live in `config.py`.

Only these log actions change a score: founder_named, work_checked, work_disputed,
dispute_settled, reviewed, probe_checked and impersonation.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace

from agentnet import config
from agentnet.network.store import Store


@dataclass
class Evidence:
    good: float = 0.0
    bad: float = 0.0

    def add(self, amount: float) -> None:
        if amount >= 0:
            self.good += amount
        else:
            self.bad -= amount


@dataclass
class _JobOutcome:
    worker_id: str
    weight: float
    passed: bool | None  # None while a person still has to decide
    reviews: list[tuple[str, float]] = field(default_factory=list)


def score(good: float, bad: float) -> int:
    """Turn good and bad evidence into a score from 0 to 100."""
    return int(100 * (config.PRIOR_GOOD + good) / (config.PRIOR_TOTAL + good + bad))


def evidence_weight(judge_score: int, same_owner: bool, earlier_jobs: int) -> float:
    """Return how much one agent's word about another counts. New accounts count for nothing."""
    if same_owner or judge_score < config.MIN_SCORE_TO_INFLUENCE:
        return 0.0
    return judge_score / 100 / (earlier_jobs + 1)


def review_amount(rating: int, weight: float) -> float:
    """Turn 1 to 5 stars into evidence, where 3 stars says nothing."""
    return (rating - 3) / 2 * config.REVIEW_WEIGHT * weight


class _Ledger:
    """The evidence so far, built by reading the log one entry at a time."""

    def __init__(self) -> None:
        self._evidence: dict[str, Evidence] = defaultdict(Evidence)
        self._outcomes: dict[str, _JobOutcome] = {}
        self._probes_passed: dict[str, int] = defaultdict(int)

    def read(self, entry: dict) -> None:
        details = entry["details"]
        match entry["action"]:
            case "agent_registered":
                self._evidence[details["agent_id"]] = Evidence()
            case "founder_named":
                self._evidence[details["agent_id"]].good += config.FOUNDER_GOOD
            case "work_checked":
                self._outcomes[details["job_id"]] = _JobOutcome(
                    details["worker_id"], details["weight"], details["passed"]
                )
            case "work_disputed":
                self._outcomes[details["job_id"]].passed = None
            case "dispute_settled":
                self._outcomes[details["job_id"]].passed = details["passed"]
            case "reviewed":
                amount = review_amount(details["rating"], details["weight"])
                self._outcomes[details["job_id"]].reviews.append((details["subject_id"], amount))
            case "probe_checked" if details["passed"]:
                self._probes_passed[details["worker_id"]] += 1
            case "probe_checked":
                self._evidence[details["worker_id"]].bad += config.FAILED_WORK_PENALTY
            case "impersonation" if details["culprit_id"]:
                self._evidence[details["culprit_id"]].bad += config.IMPERSONATION_PENALTY

    def scores(self) -> dict[str, int]:
        totals = {agent_id: replace(total) for agent_id, total in self._evidence.items()}
        for outcome in self._outcomes.values():
            if outcome.passed is None:
                continue
            penalty = -config.FAILED_WORK_PENALTY
            totals[outcome.worker_id].add(outcome.weight * (1 if outcome.passed else penalty))
            for subject_id, amount in outcome.reviews:
                totals[subject_id].add(amount)

        # Surprise checks come last, because they may only lift a score up to the cap.
        for agent_id, passes in self._probes_passed.items():
            total = totals[agent_id]
            for _ in range(passes):
                if score(total.good + config.PROBE_GOOD, total.bad) <= config.PROBE_SCORE_CAP:
                    total.good += config.PROBE_GOOD
        return {agent_id: score(total.good, total.bad) for agent_id, total in totals.items()}


def replay(entries: list[dict]) -> dict[str, int]:
    """Rebuild every agent's score from the log."""
    ledger = _Ledger()
    for entry in entries:
        ledger.read(entry)
    return ledger.scores()


def score_changes(entries: list[dict]) -> list[dict]:
    """List every change of score in order. `before` is None when an agent joins."""
    ledger, scores, changes = _Ledger(), {}, []
    for entry in entries:
        ledger.read(entry)
        after = ledger.scores()
        changes += [
            {
                "agent_id": agent_id,
                "before": scores.get(agent_id),
                "after": value,
                "action": entry["action"],
                "reason": entry["reason"],
            }
            for agent_id, value in after.items()
            if scores.get(agent_id) != value
        ]
        scores = after
    return changes


def current_scores(store: Store) -> dict[str, int]:
    return replay([entry for _, entry, _ in store.log()])
