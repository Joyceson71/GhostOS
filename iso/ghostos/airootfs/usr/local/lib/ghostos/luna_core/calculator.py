"""Exact, bounded arithmetic; no eval, imports, names or model execution."""
import ast
from fractions import Fraction
import operator

OPS={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,
     ast.Div:operator.truediv,ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod}

def calculate(expression):
    if not isinstance(expression,str) or not 1<=len(expression.strip())<=256:
        raise ValueError("Arithmetic expression must be 1–256 characters")
    try:tree=ast.parse(expression.strip(),mode="eval")
    except (SyntaxError,ValueError,RecursionError) as exc:raise ValueError("Invalid arithmetic expression") from exc
    if sum(1 for _ in ast.walk(tree))>64:raise ValueError("Expression too complex")
    def bounded(value):
        value=Fraction(value)
        if max(value.numerator.bit_length(),value.denominator.bit_length())>512:
            raise ValueError("Arithmetic result exceeds limit")
        return value
    def visit(node):
        if isinstance(node,ast.Constant) and type(node.value) is int:
            return bounded(node.value)
        if isinstance(node,ast.UnaryOp) and type(node.op) in (ast.UAdd,ast.USub):
            value=visit(node.operand)
            return -value if isinstance(node.op,ast.USub) else value
        if isinstance(node,ast.BinOp):
            left,right=visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Pow):
                if right.denominator!=1 or abs(right.numerator)>12:
                    raise ValueError("Exponent must be an integer between -12 and 12")
                return bounded(left**right.numerator)
            fn=OPS.get(type(node.op))
            if fn:return bounded(fn(left,right))
        raise ValueError("Only integer literals, parentheses and arithmetic operators are supported")
    try:return str(visit(tree.body))
    except ZeroDivisionError as exc:raise ValueError("Division by zero") from exc
