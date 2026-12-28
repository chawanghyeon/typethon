from __future__ import annotations


def abs(a: int, /) -> int:
    return a if a >= 0 else -a


def add(a: int, b: int, /) -> int:
    return a + b


def and_(a: int, b: int, /) -> int:
    return a & b


def eq(a: int, b: int, /) -> bool:
    return a == b


def floordiv(a: int, b: int, /) -> int:
    return a // b


def ge(a: int, b: int, /) -> bool:
    return a >= b


def gt(a: int, b: int, /) -> bool:
    return a > b


def invert(a: int, /) -> int:
    return ~a


def le(a: int, b: int, /) -> bool:
    return a <= b


def lshift(a: int, b: int, /) -> int:
    return a << b


def lt(a: int, b: int, /) -> bool:
    return a < b


def mod(a: int, b: int, /) -> int:
    return a % b


def mul(a: int, b: int, /) -> int:
    return a * b


def ne(a: int, b: int, /) -> bool:
    return a != b


def neg(a: int, /) -> int:
    return -a


def not_(a: bool, /) -> bool:
    return not a


def or_(a: int, b: int, /) -> int:
    return a | b


def pos(a: int, /) -> int:
    return a


def rshift(a: int, b: int, /) -> int:
    return a >> b


def sub(a: int, b: int, /) -> int:
    return a - b


def truediv(a: int, b: int, /) -> float:
    return a / b


def xor(a: int, b: int, /) -> int:
    return a ^ b


__all__ = [
    "abs",
    "add",
    "and_",
    "eq",
    "floordiv",
    "ge",
    "gt",
    "invert",
    "le",
    "lshift",
    "lt",
    "mod",
    "mul",
    "ne",
    "neg",
    "not_",
    "or_",
    "pos",
    "rshift",
    "sub",
    "truediv",
    "xor",
]
