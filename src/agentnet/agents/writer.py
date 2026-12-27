"""Writes word problems, each with its expression and answer."""

from agentnet.agents.base import Worker
from agentnet.agents.llm import DraftQuestion, LLMError
from agentnet.arithmetic import count_operations, evaluate, format_answer
from agentnet.models import Difficulty, Job, Question

ATTEMPTS = 4
GUIDE: dict[Difficulty, str] = {
    "easy": "one step: find a percentage of a number, such as how many of 60 pupils are 20%",
    "medium": "one percentage increase or decrease, such as a discount or a tax",
    "hard": "two percentage changes, one after the other, to one starting number",
}
# What to write about and the unit of the answer, one per question in turn.
# Without them, nearly every question was about buying a gadget.
SETTINGS = [
    ("students in a school", "students"),
    ("the number of trees or plants on a farm", "trees or plants"),
    ("the price of clothes in a shop", "rupees"),
    ("a restaurant bill", "rupees"),
    ("the price of a bicycle or furniture", "rupees"),
    ("the number of people in a town", "people"),
]
PROMPT = """Write one maths word problem for Class 7 students in India.
Topics: {topics}
Difficulty: {difficulty} ({guide})
Setting: {setting}

- Use friendly whole numbers, so that counts of people or things stay whole. Use ₹ for money.
- Ask for exactly one number. It counts {unit}, so do not ask for any other unit.
- The wording must contain every number needed to solve it, and no others.
- Give the starting number first, then each change in order, then ask for the final number.
  Every percentage must make that number bigger or smaller.
  Do not say what someone paid, because that is the answer.
- Good wording: "A lamp is priced at ₹240. The shop gives a 15% discount. What is the sale
  price in rupees?"
- "expression" is the sum that solves it, using only digits, + - * / and brackets.
  Write 15% as 0.15. Example: 240 * (1 - 0.15)

Do not repeat or lightly change any of these:
{earlier}
{problem}"""


class Writer(Worker):
    def do_job(self, job: Job) -> dict:
        questions: list[Question] = []
        for number, difficulty in enumerate(job.difficulties, start=1):
            self.report(job, f"writing question {number} of {len(job.difficulties)}")
            questions.append(self._write(job, difficulty, [one.text for one in questions]))
        return {"questions": [question.model_dump() for question in questions]}

    def _write(self, job: Job, difficulty: Difficulty, earlier: list[str]) -> Question:
        """Ask the model for wording and a sum, then work the sum out with a calculator."""
        setting, unit = SETTINGS[len(earlier) % len(SETTINGS)]
        problem = ""
        for _ in range(ATTEMPTS):
            draft = self.llm.ask(
                PROMPT.format(
                    topics=", ".join(job.topics),
                    difficulty=difficulty,
                    guide=GUIDE[difficulty],
                    setting=setting,
                    unit=unit,
                    earlier="\n".join(f"- {text}" for text in earlier) or "- (none yet)",
                    problem=problem,
                ),
                DraftQuestion,
            )
            try:
                answer = evaluate(draft.expression)
                if answer <= 0:
                    raise ValueError("the answer must be more than zero")
                if difficulty == "hard" and count_operations(draft.expression) < 2:
                    raise ValueError("a hard question needs at least two steps")
                if "₹" not in draft.text:
                    # Seen from the real model: "how many girls in rupees?" and 22.5 students.
                    if "rupee" in draft.text.casefold():
                        raise ValueError("it asks for rupees but is not about money")
                    if answer.denominator != 1:
                        raise ValueError("the answer must be a whole number")
                if draft.text in earlier:
                    raise ValueError("this question was already used")
            except ValueError as error:
                problem = f"\nYour last try was rejected: {error}. Write a different one."
                self.report(job, f"rejected its own draft: {error}", problem=True)
                continue
            return Question(
                text=draft.text,
                expression=draft.expression,
                answer=format_answer(answer),
                difficulty=difficulty,
            )
        raise LLMError(f"no usable {difficulty} question in {ATTEMPTS} attempts")
