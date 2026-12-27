"""The log of what happened and why, chained by hashes so that edits show."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from agentnet.network.store import Store

NETWORK = "network"
PERSON = "person"
PROBLEMS = {
    "agent_stopped",
    "agent_suspended",
    "impersonation",
    "job_cancelled",
    "network_stopped",
    "registration_refused",
    "request_refused",
    "review_refused",
    "work_disputed",
}


def _hash(previous_hash: str, entry: str) -> str:
    return hashlib.sha256(f"{previous_hash}\n{entry}".encode()).hexdigest()


def _to_text(entry: dict[str, Any]) -> str:
    return json.dumps(entry, sort_keys=True, ensure_ascii=False)


def record(store: Store, actor_id: str, action: str, reason: str, **details: Any) -> None:
    """Add an entry whose hash also covers the entry before it."""
    entry = _to_text(
        {
            "time": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "actor_id": actor_id,
            "action": action,
            "reason": reason,
            "details": details,
        }
    )
    store.append_log(entry, _hash(store.last_log_hash(), entry))


def verify_chain(store: Store) -> int | None:
    """Return the first broken entry's number, or None when no entry was changed.

    Entries cut from the very end leave no gap, so this cannot see them.
    """
    previous_hash = ""
    for number, entry, entry_hash in store.log():
        if _hash(previous_hash, _to_text(entry)) != entry_hash:
            return number
        previous_hash = entry_hash
    return None


def is_problem(entry: dict[str, Any]) -> bool:
    """Whether a person looking for trouble should see this entry."""
    details = entry["details"]
    failed_check = details.get("passed") is False
    return entry["action"] in PROBLEMS or failed_check or details.get("problem", False)
