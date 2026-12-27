"""Our own feature: surprise checks, which are jobs with an answer we already know."""

import random

from agentnet import config
from agentnet.models import Job
from agentnet.network.checks import compare_answers

# Same length as a normal worksheet, so that the number of questions gives nothing away.
QUESTIONS_PER_PROBE = 6

KNOWN_ANSWERS = {
    "A library has 250 books and 40% of them are story books. How many are story books?": "100",
    "Ravi scored 45 marks out of 60 in a test. What percentage did he score?": "75",
    "A bag costs ₹800 and is sold at a 15% discount. What is the sale price in rupees?": "680",
    "A meal costs ₹500 and 5% tax is added. What is the total bill in rupees?": "525",
    "A village of 2000 people grows by 8% in a year. What is its new population?": "2160",
    "Meena spends 30% of her ₹900 pocket money. How many rupees are left?": "630",
    "A 120 page book is 25% finished. How many pages are still to be read?": "90",
    "A phone priced ₹9000 drops by 10%. What is the new price in rupees?": "8100",
}


def choose_questions(rng: random.Random | None = None) -> list[str]:
    return (rng or random.SystemRandom()).sample(list(KNOWN_ANSWERS), QUESTIONS_PER_PROBE)


def find_problems(job: Job, answers: list[str]) -> list[str]:
    """Mark a surprise check against the known answers. A few slips are allowed."""
    wrong = compare_answers([KNOWN_ANSWERS[text] for text in job.questions], answers)
    right = len(answers) - len(wrong)
    if right >= config.PROBE_PASS_SHARE * len(answers):
        return []
    return [f"only {right} of {len(answers)} known answers were right"]
