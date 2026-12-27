from pathlib import Path

from support.native import both, reported

MODULE = """import copy
from typing import Any, Self

from typethon import inout


class Machine:
    def __init__(self, name: str, **context: Any) -> None:
        self.name: str = name
        self.context: dict[str, Any] = context

    def send(self: inout[Self], event: str, **data: Any) -> str:
        for key, value in data.items():
            self.context[key] = copy.deepcopy(value)
        return f"{self.name} {event} {data}"

    def total(self, *amounts: int, factor: int = 1, **more: int) -> int:
        return (sum(amounts) + sum(more.values())) * factor

    @staticmethod
    def labels(**fields: str) -> list[str]:
        return [f"{k}={v}" for k, v in fields.items()]


def count(**counts: dict[str, int]) -> int:
    return sum(sum(c.values()) for c in counts.values())


def store(into: inout[Machine], event: str, **others: Machine) -> int:
    into.send(event)
    return len(others)


def both_kinds(first: float, *rest: float, scale: float = 2.0, **named: float) -> list[float]:
    return [first * scale, *[r * scale for r in rest], *[n * scale for n in named.values()]]
"""

CALLS = """import mod

m = mod.Machine("m", a=1, b=[1, {"c": None}], self_=2)
print(m.context)
print(m.send("go"), m.send("go", x=1, y="t", event_=2.5), m.send(event="e", z=(1, 2) and [1, 2]))
print(m.context, list(m.context))
print(m.total(), m.total(1, 2), m.total(1, factor=3, a=2, b=3), m.total(**{"odd name": 4, "": 1}))
print(mod.Machine.labels(), m.labels(a="x", b="y"))
print(mod.count(), mod.count(a={"x": 1}, b={"y": 2, "z": 3}))
print(mod.both_kinds(1.0, 2.0, scale=3.0, x=4.0), mod.both_kinds(1.5, other=2.0))
print(mod.store(m, "s"), mod.store(m, "s", other=mod.Machine("n")))
for _ in range(2000):
    m.total(1, 2, a=3)
"""

BAD_CALLS = [
    "mod.Machine('m', name='n')",
    "mod.Machine(a=1)",
    "mod.Machine('m').send('a', event='b')",
    "mod.Machine('m').send('a', self=1)",
    "mod.Machine('m').send()",
    "mod.Machine('m').send('a', 'b')",
    "mod.Machine('m').send('a', 'b', c=1)",
    "mod.both_kinds(x=1)",
]
WRONG_TYPES = [
    "mod.Machine.labels(a='x', b=1)",
    "mod.Machine('m').total(1, a='x')",
    "mod.Machine('m').send('a', x=object())",
    "(lambda m: mod.store(m, 's', other=m))(mod.Machine('m'))",
]


def test_keywords_no_parameter_names_reach_the_dict(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLS)
    assert got == want


def test_wrong_keywords_raise_the_errors_cpython_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, reported(BAD_CALLS))
    assert got == want


REFUSED = """TypeError Machine.labels() argument 'fields' value of key 'b' must be str, not int
TypeError Machine.total() argument 'more' value of key 'a' must be int, not str
TypeError Machine.send() argument 'data' value of key 'x' must be a JSON value, not object
RuntimeError store() argument 'others' value of key 'other' is the same Machine as 'into', which store() changes; \
pass a copy for one of them
"""


def test_a_keyword_of_another_type_is_refused_by_name(tmp_path: Path) -> None:
    got, _ = both(tmp_path, MODULE, reported(WRONG_TYPES))
    assert got == REFUSED


KEYWORD_ONLY = """class Box:
    def __init__(self, n: int, *, label: str = "b", loud: bool = False) -> None:
        self.text: str = f"{label}{n}{loud}"

    def shown(self, by: int = 1, *, mark: str = "") -> str:
        return self.text * by + mark


def made(*, upper: bool = False, times: int = 1) -> str:
    return ("A" if upper else "a") * times
"""
TOO_MANY = [
    "mod.made(True)",
    "mod.made(True, times=2)",
    "mod.made(True, 2, upper=True, times=2)",
    "mod.Box(1, 'c', label='d')",
    "mod.Box(1).shown(1, '!', mark='?')",
]


def test_too_many_positional_arguments_are_counted_beside_the_keyword_only_ones(tmp_path: Path) -> None:
    got, want = both(tmp_path, KEYWORD_ONLY, reported(TOO_MANY))
    assert got == want


CLASS_METHODS = """class Account:
    def __init__(self, owner: str, balance: int) -> None:
        self.owner: str = owner
        self.balance: int = balance

    @classmethod
    def opened(cls, owner: str) -> "Account":
        return cls(owner, 5)

    @classmethod
    def rich(cls, owner: str, by: int = 100) -> "Account":
        return cls(owner, by)

    @staticmethod
    def fee(n: int) -> int:
        return n // 10
"""
WRONG_COUNTS = [
    "mod.Account.opened('a', 'b')",
    "mod.Account.opened()",
    "mod.Account.opened('a', cls=1)",
    "mod.Account.rich('a', 1, 2)",
    "mod.Account('x', 1).opened('a', 'b')",
    "mod.Account.fee(1, 2)",
]


def test_a_class_method_counts_its_class_among_the_arguments(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLASS_METHODS, reported(WRONG_COUNTS))
    assert got == want
