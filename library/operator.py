__all__ = [
    "abs",
    "add",
    "and_",
    "attrgetter",
    "concat",
    "contains",
    "eq",
    "floordiv",
    "ge",
    "gt",
    "invert",
    "itemgetter",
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


def itemgetter(first, /):
    return lambda item: item[first]


def itemgetter__2(first, second, /):
    return lambda item: (item[first], item[second])


def itemgetter__3(first, second, third, /):
    return lambda item: (item[first], item[second], item[third])


def itemgetter__4(first, second, third, fourth, /):
    return lambda item: (item[first], item[second], item[third], item[fourth])


def itemgetter__5(first, second, third, fourth, fifth, /):
    return lambda item: (item[first], item[second], item[third], item[fourth], item[fifth])


def itemgetter__6(first, second, third, fourth, fifth, sixth, /):
    return lambda item: (item[first], item[second], item[third], item[fourth], item[fifth], item[sixth])


def attrgetter(first, /):
    return lambda item: getattr(item, first)


def attrgetter__2(first, second, /):
    return lambda item: (getattr(item, first), getattr(item, second))


def attrgetter__3(first, second, third, /):
    return lambda item: (getattr(item, first), getattr(item, second), getattr(item, third))


def attrgetter__4(first, second, third, fourth, /):
    return lambda item: (getattr(item, first), getattr(item, second), getattr(item, third), getattr(item, fourth))


def attrgetter__5(first, second, third, fourth, fifth, /):
    return lambda item: (getattr(item, first), getattr(item, second), getattr(item, third), getattr(item, fourth), getattr(item, fifth))


def attrgetter__6(first, second, third, fourth, fifth, sixth, /):
    return lambda item: (getattr(item, first), getattr(item, second), getattr(item, third), getattr(item, fourth), getattr(item, fifth), getattr(item, sixth))
