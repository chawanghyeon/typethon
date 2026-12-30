from pathlib import Path

import pytest
from support.native import both, build_extension, reported, run_importing

CLASSES = """from dataclasses import dataclass


@dataclass
class Item:
    name: str
    count: int = 1


@dataclass
class Shelf:
    label: str
    items: list[Item]
    spot: tuple[int, float] = (0, 0.5)
    note: str | None = None


@dataclass
class _Hidden:
    x: int


@dataclass
class Empty:
    pass
"""

CLASS_CALLS = """import mod

a = mod.Item("apple", 3)
b = mod.Item(name="pear")
print(a, b, a.name, a.count, b.count, mod.Empty())
a.count += 2
print(a.count, a == mod.Item("apple", 5), a != b, a == 1, a == a, mod.Empty() == mod.Empty())
s = mod.Shelf("A", [a, b], note="x")
print(s)
print(s.items[1].name, s.spot, s.note)
s.label = "B"
s.items = [mod.Item("plum")]
s.note = None
s.spot = (2, 3.5)
print(s, repr(s.label), mod.Item.__hash__)
print(type(a).__name__, type(a).__module__, type(a).__qualname__)
"""

BAD_CLASS_CALLS = [
    "mod.Item()",
    "mod.Item('a', 1, 2)",
    "mod.Item('a', name='b')",
    "mod.Item('a', x=1)",
    "mod.Shelf()",
    "hash(mod.Item('a'))",
    "mod.Item('a') < mod.Item('b')",
]

TYPED_CLASS_CALLS = [
    "mod.Item(3)",
    "mod.Item('a', count='b')",
    "mod.Shelf('A', [mod.Item('a'), 1])",
    "mod.Shelf('A', [], (1, 'x'))",
    "setattr(mod.Item('a'), 'count', 'x')",
    "setattr(mod.Shelf('A', []), 'items', [None])",
    "delattr(mod.Item('a'), 'count')",
    "setattr(mod.Item('a'), 'other', 1)",
    "mod._Hidden",
]


def test_a_class_becomes_a_python_type_that_builds_compares_and_shows_like_the_dataclass(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLASSES, CLASS_CALLS)
    assert got == want


def test_a_wrong_constructor_call_raises_what_the_dataclass_raises(tmp_path: Path) -> None:
    got, want = both(tmp_path, CLASSES, reported(BAD_CLASS_CALLS))
    assert got == want


def no_attribute() -> str:
    class Item:
        __slots__ = ()

    try:
        object.__setattr__(Item(), "other", 1)
    except AttributeError as err:
        return str(err)
    return ""


def test_a_field_of_the_wrong_type_raises_type_error_naming_where_it_is(tmp_path: Path) -> None:
    build_extension(CLASSES, tmp_path)
    got = run_importing(reported(TYPED_CLASS_CALLS), tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError Item.__init__() argument 'name' must be str, not int",
        "TypeError Item.__init__() argument 'count' must be int, not str",
        "TypeError Shelf.__init__() argument 'items' item 1 must be Item, not int",
        "TypeError Shelf.__init__() argument 'spot' item 1 must be float, not str",
        "TypeError Item.count must be int, not str",
        "TypeError Shelf.items item 0 must be Item, not NoneType",
        "TypeError can't delete attribute",
        f"AttributeError {no_attribute()}",
        "AttributeError module 'mod' has no attribute '_Hidden'",
    ]


COPIED_CALLS = """import copy, dataclasses, pickle, mod

s = mod.Shelf("A", [mod.Item("apple", 3)], note="x")
for c in (copy.copy(s), copy.deepcopy(s), pickle.loads(pickle.dumps(s)), dataclasses.replace(s, label="B")):
    print(c, c == s, c is s, type(c) is mod.Shelf)
print(pickle.loads(pickle.dumps([mod.Empty(), mod.Item("a")], protocol=0)), copy.copy(mod.Empty()))
fields = [(f.name, f.type, f.default is dataclasses.MISSING or f.default) for f in dataclasses.fields(mod.Item)]
print(dataclasses.is_dataclass(s), fields)
print(dataclasses.asdict(s), dataclasses.astuple(s), mod.Shelf.__match_args__, mod.Item.__doc__)
match s:
    case mod.Shelf(label, [mod.Item(name, count)]):
        print(label, name, count)
print(mod.Shelf.__annotations__, getattr(copy, "replace", dataclasses.replace)(s, note=None))
"""


@pytest.mark.parametrize("postponed", [False, True])
def test_an_instance_copies_pickles_and_is_a_dataclass_to_python(tmp_path: Path, postponed: bool) -> None:
    module = ("from __future__ import annotations\n" if postponed else "") + CLASSES
    got, want = both(tmp_path, module, COPIED_CALLS)
    assert got == want


def test_a_field_read_from_python_is_a_copy(tmp_path: Path) -> None:
    build_extension(CLASSES, tmp_path)
    caller = "import mod\n\ns = mod.Shelf('A', [mod.Item('a')])\ns.items[0].count = 9\ns.items.append(mod.Item('b'))\n"
    got = run_importing(caller + "print(s)\n", tmp_path)
    assert got.stdout == "Shelf(label='A', items=[Item(name='a', count=1)], spot=(0, 0.5), note=None)\n"


def test_all_lists_the_classes_python_can_build(tmp_path: Path) -> None:
    module = CLASSES + '\n\n__all__ = ["Shelf"]\n'
    build_extension(module, tmp_path)
    caller = reported(["mod.Item('a')"]) + "print(mod.Shelf('A', []))\n"
    got = run_importing(caller, tmp_path)
    assert got.stdout == (
        "AttributeError module 'mod' has no attribute 'Item'\nShelf(label='A', items=[], spot=(0, 0.5), note=None)\n"
    )


FUNCTIONS = (
    CLASSES.replace("dataclass\n", "dataclass\n\nfrom typethon import inout, own\n", 1)
    + """

def total(s: Shelf) -> int:
    t = 0
    for item in s.items:
        t += item.count
    return t


def restock(s: inout[Shelf], name: own[str], count: int) -> None:
    for i in range(len(s.items)):
        if s.items[i].name == name:
            s.items[i].count += count
            return
    s.items.append(Item(name, count))


def bump(item: inout[Item], by: int) -> None:
    item.name += "!"
    item.count += by
    item.count //= by


def taken(item: own[Item]) -> Item:
    item.count += 1
    return item


def pair(a: Item, b: Item) -> int:
    return a.count + b.count


def moved(a: inout[Item], b: Item) -> None:
    a.count = b.count + 1


def make(n: int) -> list[Item]:
    return [Item(str(i), i) for i in range(n)]


def find(s: Shelf, name: str) -> Item | None:
    for item in s.items:
        if item.name == name:
            return Item(item.name + "", item.count)
    return None


def counts(items: list[Item]) -> dict[str, int]:
    d: dict[str, int] = {}
    for item in items:
        d[item.name + ""] = item.count
    return d


def loud(item: inout[Item], n: int) -> None:
    for _ in range(n):
        print(item.name)
    item.count += 1
"""
)

FUNCTION_CALLS = """import mod

s = mod.Shelf("A", [mod.Item("apple", 3)])
mod.restock(s, "pear", 2)
mod.restock(s, "apple", 4)
print(s, mod.total(s))
a = mod.Item("x", 1)
mod.bump(a, 2)
print(a, mod.pair(a, a))
print(mod.make(3), mod.find(s, "pear"), mod.find(s, "kiwi"), mod.counts(s.items))
try:
    mod.bump(a, 0)
except ZeroDivisionError as e:
    print("ZeroDivisionError", e)
print(a)
"""

TYPED_FUNCTION_CALLS = [
    "mod.moved(a, a)",
    "mod.total(1)",
    "mod.total(a)",
    "mod.counts([a, 1])",
]

REENTRANT = """import sys, mod

a = mod.Item("x" * 9)
seen = []


class Out:
    def write(self, text):
        for change in (lambda: setattr(a, "count", 0), lambda: a.count, lambda: repr(a), lambda: mod.pair(a, a)):
            try:
                change()
            except Exception as e:
                seen.append(type(e).__name__ + " " + str(e))
        return len(text)


sys.stdout = Out()
mod.loud(a, 20000)
sys.stdout = sys.__stdout__
print(sorted(set(seen)), a.count)
"""


def test_a_function_takes_and_returns_class_instances_and_changes_an_inout_one_in_place(tmp_path: Path) -> None:
    got, want = both(tmp_path, FUNCTIONS, FUNCTION_CALLS)
    assert got == want


def test_an_instance_lent_to_a_call_is_not_lent_again_or_changed_from_python(tmp_path: Path) -> None:
    build_extension(FUNCTIONS, tmp_path)
    taken = "b = mod.taken(a)\nprint(a, b, a is b)\n"
    got = run_importing(reported(["a = mod.Item('a')", *TYPED_FUNCTION_CALLS]) + taken, tmp_path)
    assert got.stdout.splitlines() == [
        "RuntimeError moved() argument 'b' is the same Item as 'a', which moved() changes; pass a copy for one of them",
        "TypeError total() argument 's' must be Shelf, not int",
        "TypeError total() argument 's' must be Shelf, not Item",
        "TypeError counts() argument 'items' item 1 must be Item, not int",
        "Item(name='a', count=1) Item(name='a', count=2) False",
    ]
    got = run_importing(REENTRANT, tmp_path)
    assert got.stdout == ("['RuntimeError Already borrowed', 'RuntimeError Already mutably borrowed'] 2\n")


METHODS = """from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Account:
    owner: str
    balance: int
    log: list[str]

    def deposit(self: inout[Self], n: int = 1) -> None:
        self.balance += n
        self.log.append("+" + str(n))

    def can_pay(self, n: int) -> bool:
        return self.balance >= n

    def summary(self) -> str:
        return self.owner + ": " + str(self.balance)

    def into_bank(self: own[Self]) -> Bank:
        return Bank([self])

    def renamed(self, owner: str) -> Account:
        return Account(owner + "", self.balance, self.log.copy())

    def _secret(self) -> int:
        return 1

    @property
    def rich(self) -> bool:
        return self.balance > 100

    @staticmethod
    def fee(n: int) -> int:
        return n // 10

    @classmethod
    def opened(cls, owner: str) -> Account:
        return cls(owner, cls.fee(55), [])


@dataclass
class Bank:
    accounts: list[Account]

    def total(self) -> int:
        t = 0
        for a in self.accounts:
            t += a.balance
        return t

    def pay_all(self: inout[Self], n: int) -> int:
        paid = 0
        for a in self.accounts:
            if a.can_pay(n):
                a.balance -= n
                paid += 1
        return paid
"""

METHOD_CALLS = """import mod

a = mod.Account("ann", 10, [])
a.deposit(5)
a.deposit()
a.deposit(n=2)
print(a, a.can_pay(3), a.can_pay(100), a.summary(), mod.Account.summary(a))
b = a.renamed("bea")
print(b, b is a)
bank = mod.Bank([mod.Account("x", 9, []), mod.Account("y", 2, [])])
print(bank.pay_all(5), bank.total(), bank)
print(mod.Account("cy", 1, []).into_bank())
print(a.rich, mod.Account("rich", 500, []).rich, mod.Account.fee(55), a.fee(n=7), mod.Account.opened("dee"))
"""

BAD_METHOD_CALLS = ["a.deposit(1, 2)", "a.can_pay()", "a.deposit(m=1)", "mod.Bank([]).total(1)"]

TYPED_METHOD_CALLS = ["a.can_pay('x')", "mod.Account.summary(1)", "a._secret()"]


def test_a_method_is_called_from_python_with_self_lent_or_copied_by_its_mode(tmp_path: Path) -> None:
    got, want = both(tmp_path, METHODS, METHOD_CALLS)
    assert got == want


def test_a_wrong_method_call_raises_what_the_method_raises(tmp_path: Path) -> None:
    caller = "import mod\n\na = mod.Account('ann', 1, [])\n"
    got, want = both(tmp_path, METHODS, reported(BAD_METHOD_CALLS).replace("import mod\n", caller, 1))
    assert got == want


def test_a_method_refuses_an_argument_of_the_wrong_type_and_hides_a_private_one(tmp_path: Path) -> None:
    build_extension(METHODS, tmp_path)
    caller = reported(["a = mod.Account('ann', 1, [])", *TYPED_METHOD_CALLS])
    caller += "bank = a.into_bank()\na.balance = 5\nprint(bank.total(), a.balance)\n"
    got = run_importing(caller, tmp_path)
    assert got.stdout.splitlines() == [
        "TypeError Account.can_pay() argument 'n' must be int, not str",
        "TypeError descriptor 'summary' for 'Account' objects doesn't apply to a 'int' object",
        "AttributeError 'Account' object has no attribute '_secret'",
        "1 5",
    ]


SIGNED = """from dataclasses import dataclass

LIMIT = 9


@dataclass
class Item:
    name: str
    count: int = -1
    spot: tuple[int, float] = (0, 0.5)

    def bump(self, by: int = LIMIT) -> int:
        return self.count + by


@dataclass
class Empty:
    pass


def total(items: list[Item], label: str = "a), b", note: str | None = None) -> int:
    return len(items)
"""

SIGNATURES = """import inspect
import mod

for f in [mod.total, mod.Item, mod.Empty, mod.Item.bump, mod.Item("a").bump]:
    print(inspect.signature(f))
print(mod.total.__doc__, mod.Item.__doc__)
"""


def test_inspect_reads_the_parameters_of_each_function_class_and_method(tmp_path: Path) -> None:
    build_extension(SIGNED, tmp_path)
    got = run_importing(SIGNATURES, tmp_path)
    assert (got.stderr, got.stdout.splitlines()) == (
        "",
        [
            "(items, label='a), b', note=None)",
            "(name, count=-1, spot=(0, 0.5))",
            "()",
            "(self, /, by=9)",
            "(by=9)",
            "None Item(name: str, count: int = -1, spot: tuple[int, float] = (0, 0.5))",
        ],
    )


INIT_CLASSES = """from dataclasses import dataclass
from typing import Self

from typethon import inout


class Account:
    def __init__(self, owner: str, balance: int = 0) -> None:
        if balance < 0:
            raise ValueError("negative balance")
        self.owner: str = owner
        self.balance: int = balance
        self.history: list[int] = []

    def deposit(self: inout[Self], amount: int) -> None:
        self.balance += amount
        self.history.append(amount)


@dataclass
class Scaled:
    x: int

    def __init__(self, x: int) -> None:
        self.x = x * 2
"""

INIT_CALLS = """import copy, inspect, pickle, mod

def params(f):
    return [(p.name, p.default) for p in inspect.signature(f).parameters.values()]

a = mod.Account("kim", 10)
a.deposit(5)
print(a.owner, a.balance, a.history, repr(a).startswith("<mod.Account object at "), a == a)
print(a == mod.Account("kim", 10), hash(a) == hash(a), params(mod.Account))
for c in (copy.copy(a), copy.deepcopy(a), pickle.loads(pickle.dumps(a))):
    print(c.owner, c.balance, c.history, c is a, type(c) is mod.Account)
for call in (lambda: mod.Account("x", -1), lambda: mod.Account(), lambda: mod.Account("x", balance="y")):
    try:
        call()
    except (TypeError, ValueError) as e:
        print(type(e).__name__)
s = mod.Scaled(3)
print(s, s == mod.Scaled(3), copy.copy(s), pickle.loads(pickle.dumps(s)), params(mod.Scaled))
"""


def test_a_class_with_init_is_built_by_init_and_copied_without_it(tmp_path: Path) -> None:
    got, want = both(tmp_path, INIT_CLASSES, INIT_CALLS)
    assert got == want


SUBCLASSES = """from dataclasses import dataclass


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> float:
        return 0.0

    def describe(self) -> str:
        return f"{self.name} of area {self.area()}"


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side

    def describe(self) -> str:
        return "a " + super().describe()


@dataclass
class Point:
    x: int


@dataclass
class Point2(Point):
    y: int = 0
"""

SUBCLASS_CALLS = """import copy, pickle, mod

s = mod.Square(1.5)
print(s.name, s.side, s.area(), s.describe(), mod.Shape("blob").describe())
print(sorted(n for n in dir(s) if not n.startswith("_")))
c = pickle.loads(pickle.dumps(s))
print(c.describe(), copy.copy(s).side)
p = mod.Point2(1, 2)
print(p, p == mod.Point2(1, 2), mod.Point2(3), pickle.loads(pickle.dumps(p)))
"""


def test_a_subclass_reaches_python_with_its_inherited_methods_and_none_of_its_hidden_ones(tmp_path: Path) -> None:
    got, want = both(tmp_path, SUBCLASSES, SUBCLASS_CALLS)
    assert got == want


BUTTON = """from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Button:
    on: Callable[[int], int]
    pressed: int
"""

REPLACED = """import mod


class Listener:
    def __call__(self, n):
        return n

    def __del__(self):
        print("left", button.pressed, button.on is abs)
        button.pressed += 1


button = mod.Button(Listener(), 3)
button.on = abs
print(button.pressed)
"""


def test_a_field_has_its_new_value_before_the_old_one_ends(tmp_path: Path) -> None:
    got, want = both(tmp_path, BUTTON, REPLACED)
    assert got == want


SETTERS = """from typing import Self

from pydantic import BaseModel, ConfigDict, Field

from typethon import inout


class Heat:
    def __init__(self, kelvin: float) -> None:
        self.kelvin: float = kelvin
        self.sets: int = 0

    @property
    def celsius(self) -> float:
        return self.kelvin - 273.0

    @celsius.setter
    def celsius(self: inout[Self], value: float) -> None:
        if value < -273.0:
            raise ValueError("too cold")
        self.kelvin = value + 273.0
        self.sets += 1


class Late(Exception):
    def __init__(self, seconds: int) -> None:
        super().__init__(f"late by {seconds}")
        self.seconds: int = seconds

    @property
    def minutes(self) -> int:
        return self.seconds // 60

    @minutes.setter
    def minutes(self: inout[Self], value: int) -> None:
        self.seconds = value * 60


class Shelf(BaseModel):
    model_config = ConfigDict(validate_assignment=True)
    size: int = Field(gt=0)
"""

SET = """import mod

h = mod.Heat(300.0)
h.celsius = 5.0
print(h.kelvin, h.celsius, h.sets)
try:
    h.celsius = -500.0
except ValueError as e:
    print(e, h.kelvin, h.sets)
try:
    del h.celsius
except AttributeError as e:
    print(e)
late = mod.Late(90)
late.minutes = 3
print(late.seconds, late.minutes)
shelf = mod.Shelf(size=2)
shelf.size = 5
try:
    shelf.size = -1
except ValueError:
    print("refused", shelf.size)
"""


def test_an_assignment_from_python_runs_the_setter_of_the_class(tmp_path: Path) -> None:
    got, want = both(tmp_path, SETTERS, SET)
    assert got == want


EMPTY = """from dataclasses import dataclass


class Marker:
    KIND = "marker"

    def name(self) -> str:
        return self.KIND


@dataclass
class Unit:
    pass


class Started:
    def __init__(self) -> None:
        self.n: int = 1
"""
EMPTY_CALLS = [
    "mod.Marker().name()",
    "mod.Marker(1)",
    "mod.Marker(1, 2)",
    "mod.Marker(n=1)",
    "mod.Unit(1)",
    "mod.Unit(n=1)",
    "mod.Started(1)",
]


def test_a_class_without_an_init_takes_no_arguments(tmp_path: Path) -> None:
    got, want = both(tmp_path, EMPTY, reported(EMPTY_CALLS))
    assert got == want


FROZEN_MODELS = """from pydantic import BaseModel, ConfigDict, Field


class Point(BaseModel):
    model_config = ConfigDict(frozen=True)

    x: int
    y: int = -1
    name: str | None = None


class Account(BaseModel):
    key: str = Field(frozen=True)
    total: float = 0


class Checked(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    key: str = Field(frozen=True)
    size: int


def total(p: Point) -> int:
    return p.x + p.y


def opened(key: str) -> Account:
    return Account(key=key)
"""

FROZEN_USE = """import mod

point = mod.Point(x=3)
print(point, mod.total(point), hash(point) == hash(mod.Point(x=3, y=-1)))
account = mod.opened("a")
account.total = 5.5
checked = mod.Checked(key="c", size=1)
checked.size = 2
for made, name in ((point, "x"), (account, "key"), (checked, "key")):
    try:
        setattr(made, name, 7)
    except (ValueError, AttributeError):
        print("refused", made)
"""


def test_python_leaves_out_a_default_and_changes_no_frozen_field_of_a_model(tmp_path: Path) -> None:
    got, want = both(tmp_path, FROZEN_MODELS, FROZEN_USE)
    assert got == want


BELOW_A_DATACLASS = """from dataclasses import dataclass


@dataclass
class Animal:
    name: str


class Dog(Animal):
    def __init__(self, name: str, age: int) -> None:
        super().__init__(name)
        self.age: int = age


@dataclass(frozen=True)
class Point:
    x: int


class Marked(Point):
    def __init__(self, x: int, mark: str) -> None:
        super().__init__(x)
        self.mark: str = mark
"""

BELOW_CALLS = """import mod

a, b = mod.Dog("rex", 1), mod.Dog("rex", 2)
print(a, a == b, a != b, a == mod.Dog("bo", 1), a == mod.Animal("rex"))
p, q = mod.Marked(1, "a"), mod.Marked(1, "b")
print(p, p == q, hash(p) == hash(q), len({p, q}))
p.mark = "c"
try:
    p.x = 5
except AttributeError:
    print("kept", p.x, p.mark)
"""


def test_a_plain_subclass_of_a_dataclass_shows_compares_and_hashes_the_fields_of_its_base(tmp_path: Path) -> None:
    got, want = both(tmp_path, BELOW_A_DATACLASS, BELOW_CALLS)
    assert got == want


MADE_APART = """from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


class Named:
    def __init__(self, name: str) -> None:
        if not name:
            raise ValueError("no name")
        self.name: str = name.upper()


def total(p: Point) -> int:
    return p.x + p.y
"""

MADE_APART_CALLS = """import mod

p = mod.Point.__new__(mod.Point, 1, 2)
p.__init__(7, 8)
print(p, mod.total(p))
p.__init__(3, y=4)
print(p, mod.total(p))
given = {"x": 5, "y": 6}
q = mod.Point.__new__(mod.Point, **given)
q.__init__(**{"x": 9, "y": 9})
print(q, mod.Point(**given), mod.Point(1, 2))
n = mod.Named.__new__(mod.Named, "a")
n.__init__("b")
print(n.name)
for wrong in (("",), (3, 4)):
    fresh = mod.Named.__new__(mod.Named, "a")
    try:
        fresh.__init__(*wrong)
        print("no error")
    except (TypeError, ValueError) as e:
        print(type(e).__name__, e)
"""


def test_an_init_called_after_new_sets_the_fields(tmp_path: Path) -> None:
    got, want = both(tmp_path, MADE_APART, MADE_APART_CALLS)
    assert got == want


DEFAULTS = """from dataclasses import dataclass, field


@dataclass
class Options:
    name: str
    retries: int = 3
    label: str | None = None
    sizes: tuple[int, int] = (1, 2)
    deep: bool = field(default=True, kw_only=True)


@dataclass(frozen=True)
class Fixed:
    rate: float = 0.5
"""

DEFAULTS_READ = """import mod

print(mod.Options.retries, mod.Options.label, mod.Options.sizes, mod.Options.deep, mod.Fixed.rate)
print(hasattr(mod.Options, "name"), hasattr(mod.Options, "retries"))
try:
    mod.Options.name
except AttributeError as e:
    print(e)
o = mod.Options("a", retries=mod.Options.retries + 1)
o.retries += 1
o.label = o.name
print(o, o.retries, o.label, mod.Options.retries, mod.Fixed().rate, mod.Options("b"))
try:
    mod.Fixed().rate = 1.0
except AttributeError:
    print("frozen")
"""


def test_a_default_is_read_from_the_class(tmp_path: Path) -> None:
    got, want = both(tmp_path, DEFAULTS, DEFAULTS_READ)
    assert got == want


SET_DEFAULTS = """
def kept(words: list[str], skip: set[str] = set(), most: int = 3) -> list[str]:
    return [w for w in words if w not in skip][:most]
"""


def test_a_default_that_a_text_signature_cannot_hold_is_shown_as_dots(tmp_path: Path) -> None:
    calls = "import inspect, mod\nprint(inspect.signature(mod.kept), mod.kept(['a']))"
    build_extension(SET_DEFAULTS, tmp_path)
    assert run_importing(calls, tmp_path).stdout == "(words, skip=Ellipsis, most=3) ['a']\n"
