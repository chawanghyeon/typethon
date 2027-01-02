__all__ = [
    "abs",
    "add",
    "and_",
    "concat",
    "contains",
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
    "pow",
    "rshift",
    "sub",
    "truediv",
    "truth",
    "xor",
]


def add[A, B](a: A, b: B, /):
    return a + b


def sub[A, B](a: A, b: B, /):
    return a - b


def mul[A, B](a: A, b: B, /):
    return a * b


def truediv[A, B](a: A, b: B, /):
    return a / b


def floordiv[A, B](a: A, b: B, /):
    return a // b


def mod[A, B](a: A, b: B, /):
    return a % b


def pow[A, B](a: A, b: B, /):
    return a ** b


def lshift[A, B](a: A, b: B, /):
    return a << b


def rshift[A, B](a: A, b: B, /):
    return a >> b


def and_[A, B](a: A, b: B, /):
    return a & b


def or_[A, B](a: A, b: B, /):
    return a | b


def xor[A, B](a: A, b: B, /):
    return a ^ b


def eq[A, B](a: A, b: B, /) -> bool:
    return a == b


def ne[A, B](a: A, b: B, /) -> bool:
    return a != b


def lt[A, B](a: A, b: B, /) -> bool:
    return a < b


def le[A, B](a: A, b: B, /) -> bool:
    return a <= b


def gt[A, B](a: A, b: B, /) -> bool:
    return a > b


def ge[A, B](a: A, b: B, /) -> bool:
    return a >= b


def neg[A](a: A, /):
    return -a


def pos[A](a: A, /):
    return +a


def invert[A](a: A, /):
    return ~a


def abs[A](a: A, /):
    return a if a >= 0 else -a


def not_[A](a: A, /) -> bool:
    return not a


def truth[A](a: A, /) -> bool:
    return bool(a)


def concat[A](a: A, b: A, /):
    return a + b


def contains[A, B](a: A, b: B, /) -> bool:
    return b in a
