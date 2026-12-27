"""SQLite storage. The only module that contains SQL."""

import json
import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from agentnet.errors import Refused
from agentnet.models import AgentProfile, AgentStatus, Job, Review, RunInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY, name_key TEXT UNIQUE NOT NULL, profile TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, job TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (
    job_id TEXT, reviewer_id TEXT, review TEXT NOT NULL, PRIMARY KEY (job_id, reviewer_id)
);
CREATE TABLE IF NOT EXISTS nonces (
    agent_id TEXT, nonce TEXT, used_at REAL NOT NULL, PRIMARY KEY (agent_id, nonce)
);
CREATE TABLE IF NOT EXISTS log (
    number INTEGER PRIMARY KEY, entry TEXT NOT NULL, hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS flags (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS run (id INTEGER PRIMARY KEY CHECK (id = 1), info TEXT NOT NULL);
"""


class Store:
    """Agents, jobs, reviews, used one-time numbers and the audit log."""

    def __init__(self, path: Path, read_only: bool = False) -> None:
        if read_only:
            self._db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(path, check_same_thread=False)
            self._db.executescript(SCHEMA)
        self._lock = threading.RLock()
        self._unannounced: list[tuple[int, dict]] = []
        self.on_log: Callable[[int, dict], None] | None = None  # Told of each saved entry.

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Run one request at a time, and save all of its changes or none.

        A refusal still saves, because the log must show what was refused.
        """
        with self._lock:
            try:
                yield
            except Refused:
                self._save()
                raise
            except BaseException:
                self._db.rollback()
                self._unannounced.clear()
                raise
            self._save()

    def _save(self) -> None:
        self._db.commit()
        entries, self._unannounced = self._unannounced, []
        for number, entry in entries:
            if self.on_log:
                self.on_log(number, entry)

    # Agents

    def add_agent(self, profile: AgentProfile) -> bool:
        """Return False if the ID or the name is already taken."""
        row = (profile.agent_id, profile.name.casefold(), profile.model_dump_json())
        cursor = self._db.execute("INSERT OR IGNORE INTO agents VALUES (?, ?, ?)", row)
        return cursor.rowcount == 1

    def agent(self, agent_id: str) -> AgentProfile | None:
        row = self._db.execute(
            "SELECT profile FROM agents WHERE agent_id = ?", (agent_id,)
        ).fetchone()
        return AgentProfile.model_validate_json(row[0]) if row else None

    def agents(self) -> list[AgentProfile]:
        rows = self._db.execute("SELECT profile FROM agents ORDER BY rowid")
        return [AgentProfile.model_validate_json(row[0]) for row in rows]

    def set_agent_status(self, agent: AgentProfile, status: AgentStatus) -> None:
        profile = agent.model_copy(update={"status": status})
        self._db.execute(
            "UPDATE agents SET profile = ? WHERE agent_id = ?",
            (profile.model_dump_json(), agent.agent_id),
        )

    # Jobs and reviews

    def save_job(self, job: Job) -> None:
        self._db.execute(
            "INSERT INTO jobs VALUES (?, ?) ON CONFLICT (job_id) DO UPDATE SET job = excluded.job",
            (job.job_id, job.model_dump_json()),
        )

    def job(self, job_id: str) -> Job | None:
        row = self._db.execute("SELECT job FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return Job.model_validate_json(row[0]) if row else None

    def jobs(self) -> list[Job]:
        rows = self._db.execute("SELECT job FROM jobs ORDER BY rowid")
        return [Job.model_validate_json(row[0]) for row in rows]

    def add_review(self, reviewer_id: str, review: Review) -> bool:
        """Return False if this agent has already reviewed this job."""
        row = (review.job_id, reviewer_id, review.model_dump_json())
        cursor = self._db.execute("INSERT OR IGNORE INTO reviews VALUES (?, ?, ?)", row)
        return cursor.rowcount == 1

    # One-time numbers

    def use_nonce(self, agent_id: str, nonce: str, now: float, forget_before: float) -> bool:
        """Return False if the number was used before."""
        self._db.execute("DELETE FROM nonces WHERE used_at < ?", (forget_before,))
        cursor = self._db.execute(
            "INSERT OR IGNORE INTO nonces VALUES (?, ?, ?)", (agent_id, nonce, now)
        )
        return cursor.rowcount == 1

    # The run this network was started for

    def save_run(self, info: RunInfo) -> None:
        self._db.execute("INSERT OR REPLACE INTO run VALUES (1, ?)", (info.model_dump_json(),))

    def run(self) -> RunInfo | None:
        row = self._db.execute("SELECT info FROM run").fetchone()
        return RunInfo.model_validate_json(row[0]) if row else None

    # Log and flags

    def append_log(self, entry: str, entry_hash: str) -> None:
        cursor = self._db.execute(
            "INSERT INTO log (entry, hash) VALUES (?, ?)", (entry, entry_hash)
        )
        self._unannounced.append((cursor.lastrowid, json.loads(entry)))

    def log(self) -> list[tuple[int, dict, str]]:
        """Return each entry's number, content and hash, oldest first."""
        rows = self._db.execute("SELECT number, entry, hash FROM log ORDER BY number")
        return [(number, json.loads(entry), entry_hash) for number, entry, entry_hash in rows]

    def last_log_hash(self) -> str:
        row = self._db.execute("SELECT hash FROM log ORDER BY number DESC LIMIT 1").fetchone()
        return row[0] if row else ""

    def flag(self, name: str) -> bool:
        return bool(self._db.execute("SELECT 1 FROM flags WHERE name = ?", (name,)).fetchone())

    def set_flag(self, name: str, on: bool) -> None:
        if on:
            self._db.execute("INSERT OR IGNORE INTO flags VALUES (?)", (name,))
        else:
            self._db.execute("DELETE FROM flags WHERE name = ?", (name,))
