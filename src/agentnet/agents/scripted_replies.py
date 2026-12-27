"""Questions used when no AI model is running: wording, correct expression, difficulty."""

from agentnet.models import Difficulty

QUESTIONS: list[tuple[str, str, Difficulty]] = [
    (
        "A class has 40 students and 45% of them walk to school. How many students walk?",
        "0.45 * 40",
        "easy",
    ),
    (
        "Asha scored 18 marks out of 25 in a quiz. What percentage did she score?",
        "18 / 25 * 100",
        "easy",
    ),
    (
        "A water tank holds 600 litres and is 35% full. How many litres are in it?",
        "0.35 * 600",
        "easy",
    ),
    (
        "A cricket bat costs ₹1200 and has a 20% discount. What is the sale price in rupees?",
        "1200 * (1 - 0.20)",
        "medium",
    ),
    (
        "A dinner bill is ₹850 and 12% tax is added to it. What is the total in rupees?",
        "850 * (1 + 0.12)",
        "medium",
    ),
    (
        "A plant 80 cm tall grows by 15% in a month. How tall is it now in centimetres?",
        "80 * (1 + 0.15)",
        "medium",
    ),
    (
        "A ₹2000 jacket has a 25% discount, and then 10% tax is added to the reduced price. "
        "What is the final price in rupees?",
        "2000 * (1 - 0.25) * (1 + 0.10)",
        "hard",
    ),
    (
        "A shop buys a chair for ₹500, marks it up by 40%, and then gives a 10% discount on "
        "the marked price. What is its profit in rupees?",
        "500 * (1 + 0.40) * (1 - 0.10) - 500",
        "hard",
    ),
    (
        "In a school of 900 pupils, 60% are girls and 25% of the girls play chess. "
        "How many girls play chess?",
        "900 * 0.60 * 0.25",
        "hard",
    ),
]
