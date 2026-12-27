"""Exact arithmetic for word problems: a calculator for agents, and a check for the network."""

import ast
import operator
import re
from fractions import Fraction

MAX_LENGTH = 200
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def _parse(expression: str) -> ast.expr:
    if len(expression) > MAX_LENGTH:
        raise ValueError("expression is too long")
    try:
        return ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise ValueError(f"cannot read the expression {expression!r}") from error


def evaluate(expression: str) -> Fraction:
    """Work out numbers with + - * / and brackets. Anything else is refused, never run."""

    def visit(node: ast.expr) -> Fraction:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return Fraction(str(node.value))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -visit(node.operand)
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](visit(node.left), visit(node.right))
        raise ValueError(f"only plain arithmetic is allowed, not {expression!r}")

    try:
        return visit(_parse(expression))
    except ZeroDivisionError as error:
        raise ValueError(f"{expression!r} divides by zero") from error


def count_operations(expression: str) -> int:
    return sum(isinstance(node, ast.BinOp) for node in ast.walk(_parse(expression)))


def parse_answer(answer: str) -> Fraction:
    """Read an answer such as "36", "₹1,250.50" or "15%"."""
    number = re.sub(r"^(₹|Rs\.?)|[,%\s]", "", answer.strip())
    try:
        return Fraction(number)
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError(f"cannot read the answer {answer!r}") from error


def format_answer(value: Fraction) -> str:
    """Write a whole number as it is, and anything else to at most two decimal places."""
    if value.denominator == 1:
        return str(value.numerator)
    return f"{float(value):.2f}".rstrip("0").rstrip(".")


def same_answer(left: Fraction, right: Fraction) -> bool:
    """Compare with room for rounding to two decimal places."""
    return abs(left - right) <= Fraction(1, 100)
