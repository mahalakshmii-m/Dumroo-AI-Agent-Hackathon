"""Settings, and every number that affects trust, in one place."""

import os
from dataclasses import dataclass, field
from pathlib import Path

# Requests
MAX_REQUEST_AGE_SECONDS = 60

# Discovery
TRUST_WEIGHT = 0.7
SKILL_FIT_WEIGHT = 0.3

# Reputation: score = 100 * (PRIOR_GOOD + good) / (PRIOR_TOTAL + good + bad)
PRIOR_GOOD = 1.0
PRIOR_TOTAL = 4.0
FOUNDER_GOOD = 4.0
FAILED_WORK_PENALTY = 5.0
REVIEW_WEIGHT = 0.5
IMPERSONATION_PENALTY = 10.0
MIN_SCORE_TO_INFLUENCE = 50
PROBE_GOOD = 0.5
PROBE_SCORE_CAP = 45
PROBE_PASS_SHARE = 0.6

# Work
MAX_ATTEMPTS_PER_JOB = 3
JOB_TIMEOUT_SECONDS = 900
POLL_SECONDS = 0.1


# Files: always the project's own data folder, whatever folder the command is run from
DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Settings:
    """Values that differ between machines, read from the environment."""

    llm: str = field(default_factory=lambda: os.getenv("AGENTNET_LLM", "ollama"))
    model: str = field(default_factory=lambda: os.getenv("AGENTNET_MODEL", "qwen3.5:4b"))
    ollama_url: str = field(
        default_factory=lambda: os.getenv("AGENTNET_OLLAMA_URL", "http://127.0.0.1:11434")
    )
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("AGENTNET_DATA_DIR") or DATA_DIR))
