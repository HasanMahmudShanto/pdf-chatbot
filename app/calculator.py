"""
Safe arithmetic for calculation questions.

The LLM never does the maths. It only writes an expression such as
    40 + 2.1*70 - 1.5*5
using numbers from the question and the book, and Python evaluates it here.
Only numbers, + - * / **, brackets and a few maths functions are allowed:
no names, no imports, no function calls other than the ones listed.
"""
import ast
import math
import operator
import re

OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos,
}
FUNCTIONS = {"exp": math.exp, "log": math.log, "sqrt": math.sqrt}
ALWAYS_ALLOWED_NUMBERS = {0.0, 1.0, 2.0, 100.0, 1000.0}   # e.g. 1 in 1/(1+exp(-z)), 100 for percent


class CalculationError(ValueError):
    pass


def numbers_in(text):
    cleaned = text.replace("−", "-").replace(",", "")
    cleaned = re.sub(r"(\d) (\d{3})\b", r"\1\2", cleaned)          # "10 000" -> "10000"
    return {abs(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", cleaned)}


def evaluate(expression):
    expression = expression.replace("×", "*").replace("−", "-").replace("^", "**")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as e:
        raise CalculationError(f"not a valid expression: {expression}") from e

    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](walk(node.operand))
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in FUNCTIONS and len(node.args) == 1):
            return FUNCTIONS[node.func.id](walk(node.args[0]))
        raise CalculationError(f"not allowed in a calculation: {ast.dump(node)[:60]}")

    try:
        return walk(tree)
    except ZeroDivisionError as e:
        raise CalculationError("division by zero") from e


def check_numbers(expression, source_text, question=""):
    """Every number in the expression must come from the question or the book's chunks,
    so the LLM cannot slip in a number of its own.
    Sums and differences of two numbers in the QUESTION are also allowed
    (e.g. 300 flagged - 95 fraud = 205 false alarms)."""
    q = sorted(numbers_in(question))
    derived = {round(a + b, 10) for a in q for b in q} | {round(abs(a - b), 10) for a in q for b in q}
    base = numbers_in(source_text) | numbers_in(question) | ALWAYS_ALLOWED_NUMBERS | derived
    allowed = set(base)
    for n in base:                                   # 5% may be written as 0.05, 90% as 0.9 (= 1 - 0.1)
        allowed |= {round(n / 100, 10), round(1 - n / 100, 10), round(1 - n, 10)}
    unknown = sorted(n for n in numbers_in(expression) if round(n, 10) not in allowed)
    if unknown:
        raise CalculationError(f"numbers not found in the question or the book: {unknown}")


def format_number(x):
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}"
    decimals = 2 if abs(x) >= 10 else 4              # 31.67 (%), but 0.8808 (probability)
    return f"{x:,.{decimals}f}".rstrip("0").rstrip(".")
