"""Connection to the AI model: a local one through Ollama, or fixed replies."""

import itertools
import time
from collections.abc import Mapping
from typing import Protocol, Self, TypeVar

import httpx
from pydantic import BaseModel, Field, ValidationError, model_validator

from agentnet.agents.scripted_replies import QUESTIONS
from agentnet.config import Settings
from agentnet.models import Difficulty, Topic

T = TypeVar("T", bound=BaseModel)
ATTEMPTS = 3
FIRST_SEED = 7
# JSON allows endless blank space, and small models sometimes write it until the time runs out.
# Without the hint, 5 of 20 replies did so. The limit ends any that still do, and we ask again.
MAX_REPLY_TOKENS = 300
JSON_HINT = "\nReply with JSON on one line, with no extra spaces or line breaks."


class Blueprint(BaseModel):
    """Planner's reading of the teacher's request."""

    title: str
    topics: list[Topic]
    # Asked before the list, because the small model often planned three questions out of six.
    question_count: int
    difficulties: list[Difficulty] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def _one_difficulty_per_question(self) -> Self:
        if len(self.difficulties) != self.question_count:
            raise ValueError("the plan does not have one difficulty for each question")
        return self


class DraftQuestion(BaseModel):
    text: str
    expression: str


class Solution(BaseModel):
    expression: str


class LLMError(Exception):
    """The model could not be reached, or never gave a usable reply."""


class LLM(Protocol):
    name: str

    def ask(self, prompt: str, reply_type: type[T]) -> T:
        """Return a reply that matches `reply_type`."""
        ...


class OllamaLLM:
    """Local open source model. Sends the reply type's JSON schema as `format`."""

    def __init__(self, url: str, model: str) -> None:
        self.name = f"{model} (local, through Ollama)"
        self._model = model
        self._http = httpx.Client(base_url=url, timeout=300)
        # A new seed for every request. With the same one, a rejected draft came back unchanged.
        self._seeds = itertools.count(FIRST_SEED)

    def ask(self, prompt: str, reply_type: type[T]) -> T:
        problem = ""
        for _ in range(ATTEMPTS):
            try:
                response = self._http.post(
                    "/api/chat",
                    json={
                        "model": self._model,
                        "messages": [{"role": "user", "content": prompt + JSON_HINT}],
                        "format": reply_type.model_json_schema(),
                        "stream": False,
                        "think": False,
                        "options": {
                            "temperature": 0.4,
                            "seed": next(self._seeds),
                            "num_predict": MAX_REPLY_TOKENS,
                        },
                    },
                )
                response.raise_for_status()
                return reply_type.model_validate_json(response.json()["message"]["content"])
            except httpx.HTTPStatusError as error:
                raise LLMError(
                    f"Ollama refused the request: {error.response.text[:200]}"
                ) from error
            except httpx.HTTPError as error:
                raise LLMError(
                    f"Cannot reach Ollama ({error}). Start it, or use --llm scripted."
                ) from error
            except ValidationError as error:
                problem = str(error)
        raise LLMError(f"the model gave no usable reply in {ATTEMPTS} attempts: {problem}")


class ScriptedLLM:
    """Fixed replies, for tests and for machines without a model.

    It recognises the exact prompts that our agents send. It does not think.
    """

    def __init__(self, delay: float = 0, extra_solutions: Mapping[str, str] | None = None) -> None:
        self.name = "fixed replies (no AI model)"
        self._delay = delay
        self._solutions = {text: expression for text, expression, _ in QUESTIONS}
        self._solutions.update(extra_solutions or {})

    def ask(self, prompt: str, reply_type: type[T]) -> T:
        time.sleep(self._delay)
        if reply_type is Blueprint:
            return Blueprint(
                title="Class 7 worksheet: percentages",
                topics=["percentages", "discounts", "tax"],
                question_count=6,
                difficulties=["easy", "easy", "medium", "medium", "hard", "hard"],
            )
        if reply_type is DraftQuestion:
            for text, expression, difficulty in QUESTIONS:
                if f"Difficulty: {difficulty}" in prompt and text not in prompt:
                    return DraftQuestion(text=text, expression=expression)
        if reply_type is Solution:
            for text, expression in self._solutions.items():
                if text in prompt:
                    return Solution(expression=expression)
        raise LLMError("there is no fixed reply for this prompt; use --llm ollama")


def make_llm(settings: Settings, delay: float = 0) -> LLM:
    if settings.llm == "ollama":
        return OllamaLLM(settings.ollama_url, settings.model)
    if settings.llm == "scripted":
        return ScriptedLLM(delay)
    raise LLMError(f"AGENTNET_LLM must be ollama or scripted, not {settings.llm!r}")
