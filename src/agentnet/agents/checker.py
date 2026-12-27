"""Solves each question from its wording alone, without seeing the answer key."""

from agentnet.agents.base import Worker
from agentnet.agents.llm import LLMError, Solution
from agentnet.arithmetic import evaluate, format_answer
from agentnet.models import Job

ATTEMPTS = 3
PROMPT = """Solve this Class 7 maths word problem.

{question}

Reply with "expression": the sum that gives the answer, using only digits, + - * / and brackets.
Write 15% as 0.15. If the question asks for a percentage, the sum must give 75, not 0.75.
Example: 240 * (1 - 0.15)
For one change after another, multiply once for each: 240 * (1 - 0.15) * (1 + 0.05)
{problem}"""


class Checker(Worker):
    def do_job(self, job: Job) -> dict:
        answers = []
        for number, question in enumerate(job.questions, start=1):
            self.report(job, f"solving question {number} of {len(job.questions)}")
            answers.append(self._solve(job, question))
        return {"answers": answers}

    def _solve(self, job: Job, question: str) -> str:
        problem = ""
        for _ in range(ATTEMPTS):
            solution = self.llm.ask(PROMPT.format(question=question, problem=problem), Solution)
            try:
                return format_answer(evaluate(solution.expression))
            except ValueError as error:
                problem = f"\nYour last try was rejected: {error}."
                self.report(job, f"rejected its own answer: {error}", problem=True)
        raise LLMError(f"no usable answer in {ATTEMPTS} attempts")
