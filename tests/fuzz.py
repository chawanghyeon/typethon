import argparse
import ast
import random
import re
import sys
import tempfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fuzz_modern import Modern
from native import GUARD, PANIC, run_cpython, run_native

from typethon import driver
from typethon.errors import CompileError, InternalError, apply_fixes
from typethon.format_spec import parse

RISKY = 0.1
RAISED = re.compile(r"^(?:__main__\.)?(IndexError|ZeroDivisionError|KeyError|Oops): ", re.MULTILINE)
CAUGHT = "(IndexError, ZeroDivisionError, KeyError, Oops)"
HEADER = """from __future__ import annotations

import copy
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Oops(ValueError):
    pass


@dataclass
class Item:
    name: str
    n: int


@dataclass
class Shape:
    name: str
    size: int

    def area(self) -> int:
        return self.size % 1009

    def grow(self: inout[Self], k: int) -> None:
        self.size = (self.size + k) % 1009


@dataclass
class Square(Shape):
    def area(self) -> int:
        return self.size * self.size % 1009


@dataclass
class Box(Generic[T]):
    value: T

    def holds(self, v: T) -> bool:
        return self.value == v

    def put(self: inout[Self], v: own[T]) -> None:
        self.value = v


@dataclass
class Tagged(Box[T]):
    tag: str


def count_of(xs: Sequence[T], x: T) -> int:
    n = 0
    for y in xs:
        if y == x:
            n += 1
    return n


def pick(a: own[T], b: own[T], left: bool) -> T:
    return a if left else b


def areas(shapes: list[Shape]) -> int:
    t = 0
    for s in shapes:
        t = (t + s.area()) % 100003
    return t


def evens(xs: list[int]) -> Iterator[int]:
    for x in xs:
        if x % 2 == 0:
            yield x


def each(xs: list[int]) -> Iterator[int]:
    yield from xs


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x) % 1009


def checked(n: int) -> int:
    if n > 500:
        raise Oops("too big: " + str(n))
    return n


def total(xs: list[int]) -> int:
    t = 0
    for x in xs:
        t = (t + x) % 100003
    return t


def push(xs: inout[list[int]], v: int) -> None:
    xs.append(v)


def take(xs: own[list[int]]) -> int:
    return len(xs)


def label(it: Item) -> str:
    return it.name + str(it.n)


def bump(it: inout[Item], k: int) -> None:
    it.n = (it.n + k) % 1009


def make(name: own[str], n: int) -> Item:
    return Item(name, n)


def names(items: list[Item]) -> list[str]:
    out: list[str] = []
    for it in items:
        out.append(it.name + "")
    return out


def main() -> None:
"""

TYPES = ["int", "str", "list[int]", "list[str]", "Item", "list[Item]", "dict[str, int]", "dict[int, list[str]]"]
TYPES += ["Shape", "list[Shape]", "Box[int]", "Box[str]", "Tagged[str]", "int | None", "str | None"]
OBJECTS = {"Item", "Shape"}
ANNOTATED = {"Shape", "list[Shape]", "int | None", "str | None"}
BOXES = ["Box[int]", "Box[str]", "Tagged[str]"]
WORDS = ['"a"', '"bc"', '""', '"x y"', '"Q"', '" é,a "', '"a,b,"']


@dataclass
class Var:
    type: str
    level: int
    alive: bool = True


@dataclass
class Env:
    vars: dict[str, Var] = field(default_factory=dict)
    frozen: set[str] = field(default_factory=set)
    loop_vars: dict[str, str] = field(default_factory=dict)
    moved: set[str] = field(default_factory=set)
    level: int = 0
    wild: bool = False

    def alive(self, t: str) -> list[str]:
        return [n for n, v in self.vars.items() if v.type == t and (v.alive or self.wild)]

    def movable(self, t: str) -> list[str]:
        ok = [n for n in self.alive(t) if self.vars[n].level == self.level and n not in self.frozen]
        return self.alive(t) if self.wild else ok

    def mutable(self, t: str) -> list[str]:
        return [n for n in self.alive(t) if n not in self.frozen or self.wild]


def comparisons(a: str, b: str) -> list[str]:
    return [f"{a} < {b}", f"{a} == {b}", f"{a} >= {b}"]


class Generator:
    def __init__(self, seed: int, wild: bool = False) -> None:
        self.rng = random.Random(seed)
        self.env = Env(wild=wild)
        self.count = 0
        self.lines: list[str] = []
        self.indent = 1

    def program(self) -> str:
        for _ in range(self.rng.randint(15, 30)):
            self.statement(depth=2)
        self.emit("print(" + ", ".join(self.int_expr(1) for _ in range(2)) + ")")
        return HEADER + "\n".join(self.lines) + GUARD

    def fresh(self, prefix: str = "v") -> str:
        self.count += 1
        return f"{prefix}{self.count}"

    def bind(self, name: str, t: str) -> None:
        self.env.vars[name] = Var(t, self.env.level)

    def emit(self, line: str) -> None:
        self.lines.append("    " * self.indent + line)

    def pick_mutable(self, t: str) -> str | None:
        return self.pick(self.env.mutable(t))

    def pick_alive(self, t: str) -> str | None:
        return self.pick(self.env.alive(t))

    def pick(self, options: list[str]) -> str | None:
        return self.rng.choice(options) if options else None

    def risky(self, forms: list[str]) -> list[str]:
        return forms if self.rng.random() < RISKY else []

    def indexed(self, seq: str, index: str, fallback: str) -> list[str]:
        return [f"({seq}[{index} % len({seq})] if len({seq}) > 0 else {fallback})", *self.risky([f"{seq}[{index}]"])]

    def int_expr(self, depth: int) -> str:
        leaves = [str(self.rng.randint(-20, 20)), *self.env.alive("int"), *self.loop_ints()]
        lists = self.env.alive("list[int]")
        items = self.env.alive("Item")
        if lists:
            xs = self.rng.choice(lists)
            leaves += [f"len({xs})", f"total({xs})", f"count_of({xs}, {self.rng.randint(-3, 3)})"]
            leaves.append(f"sum(evens({xs})) % 1009")
        if items:
            leaves.append(f"{self.rng.choice(items)}.n")
        leaves += self.object_ints()
        if depth <= 0 or self.rng.random() < 0.4:
            return self.rng.choice(leaves)
        return self.int_compound(depth - 1, lists)

    def object_ints(self) -> list[str]:
        leaves = []
        shape, shapes = self.pick_alive("Shape"), self.pick_alive("list[Shape]")
        box, maybe = self.pick_alive("Box[int]"), self.pick_alive("int | None")
        if shape:
            leaves += [f"{shape}.area()", f"{shape}.size"]
        if shapes:
            leaves += [f"areas({shapes})", f"len({shapes})"]
        if box:
            leaves.append(f"{box}.value")
        if maybe:
            leaves.append(f"({maybe} if {maybe} is not None else -1)")
        return leaves

    def loop_ints(self) -> list[str]:
        return [n for n, t in self.env.loop_vars.items() if t == "int"]

    def int_pair(self, depth: int) -> tuple[str, str]:
        return self.int_expr(depth), self.int_expr(depth)

    def int_compound(self, depth: int, lists: list[str]) -> str:
        a, b = self.int_pair(depth)
        forms = [f"({a} + {b}) % 1009", f"({a} * {b}) % 1009", f"{a} - {b}", f"{a} // ({b} % 7 + 1)"]
        forms += [f"abs({a})", f"min({a}, {b})", f"max({a}, {b})", f"({a} if {self.bool_expr(0)} else {b})"]
        forms += [f"pick({a}, {b}, {self.bool_expr(0)})", f"apply(lambda v: v * 3 + {b}, {a})"]
        if lists:
            forms += self.indexed(self.rng.choice(lists), a, b)
        forms += self.risky([f"{a} // {b}", f"{a} % {b}"])
        return f"({self.rng.choice(forms)})"

    def bool_expr(self, depth: int) -> str:
        a, b = self.int_pair(depth)
        forms = comparisons(a, b)
        strs = self.env.alive("str")
        if strs:
            s = self.rng.choice(strs)
            forms += [f"{s} == {self.rng.choice(WORDS)}", f"len({s}) > {self.rng.randint(0, 3)}"]
        for t in ("list[int]", "list[str]"):
            seqs = self.env.alive(t)
            if seqs:
                forms += comparisons(self.rng.choice(seqs), f"{self.rng.choice(seqs)}[{self.rng.randint(-2, 2)}:]")
        forms += self.object_bools(a)
        if depth > 0:
            forms += [f"not ({self.bool_expr(depth - 1)})", f"{self.bool_expr(0)} and {self.bool_expr(0)}"]
        return self.rng.choice(forms)

    def object_bools(self, n: str) -> list[str]:
        forms = []
        shapes, box = self.env.alive("Shape"), self.pick_alive("Box[int]")
        if shapes:
            forms.append(f"{self.rng.choice(shapes)} == {self.rng.choice(shapes)}")
        if box:
            forms.append(f"{box}.holds({n})")
        forms += [f"{name} is None" for name in self.env.alive("int | None") + self.env.alive("str | None")][:1]
        return forms

    def str_read(self) -> str:
        options = [*WORDS, *self.env.alive("str")]
        for t in OBJECTS:
            options += [f"{name}.name" for name in self.env.alive(t)][:1]
        for t in BOXES[1:]:
            options += [f"{name}.value" for name in self.env.alive(t)][:1]
        options += [f"{name}.tag" for name in self.env.alive("Tagged[str]")][:1]
        options += [f'({name} if {name} is not None else "-")' for name in self.env.alive("str | None")][:1]
        return self.rng.choice(options)

    def str_owned(self) -> str:
        forms = [self.rng.choice(WORDS), f"{self.str_read()} + {self.str_read()}", f"str({self.int_expr(1)})"]
        forms += [f"{self.str_read()} * ({self.int_expr(1)} % 4)", f"make({self.rng.choice(WORDS)}, 0).name"]
        forms.append(f"pick({self.str_read()}, {self.str_read()}, {self.bool_expr(0)})")
        return self.rng.choice(forms + self.labels() + self.str_parts())

    def labels(self) -> list[str]:
        items = self.env.alive("Item")
        return [f"label({self.rng.choice(items)})"] if items else []

    def str_parts(self) -> list[str]:
        s, a, b = self.str_read(), self.int_expr(1), self.int_expr(1)
        forms = [f"{s}[{a}:{b}]", f"{s}[:{a}]", f"{s}[{a}:]", f"{s}.strip()", f"{s}.rstrip({self.str_read()})"]
        forms += self.indexed(s, a, self.rng.choice(WORDS))
        strs = self.env.alive("list[str]")
        if strs:
            forms.append(f"{self.rng.choice(WORDS)}.join({self.rng.choice(strs)})")
        return forms

    def owned(self, t: str) -> str:
        if t.startswith("dict"):
            return self.dict_owned(t)
        if t.startswith("list"):
            return self.list_owned(t)
        if t.endswith(" | None"):
            return "None" if self.rng.random() < 0.3 else self.owned(t.removesuffix(" | None"))
        makers: dict[str, Callable[[], str]] = {
            "int": lambda: self.int_expr(2),
            "str": self.str_owned,
            "Item": lambda: f"make({self.str_owned()}, {self.int_expr(1)})",
            "Shape": self.shape_owned,
            "Box[int]": lambda: f"Box({self.int_expr(1)})",
            "Box[str]": lambda: f"Box({self.str_owned()})",
            "Tagged[str]": lambda: f"Tagged({self.str_owned()}, {self.rng.choice(WORDS)})",
        }
        return makers[t]()

    def shape_owned(self) -> str:
        copies = self.env.alive("Shape")
        if copies and self.rng.random() < 0.2:
            return f"copy.deepcopy({self.rng.choice(copies)})"
        return f"{self.rng.choice(['Shape', 'Square'])}({self.str_owned()}, {self.int_expr(1)})"

    def dict_owned(self, t: str) -> str:
        copies = self.env.alive(t)
        if copies and self.rng.random() < 0.3:
            source = self.rng.choice(copies)
            return f"{source}.copy()" if t == "dict[str, int]" else f"copy.deepcopy({source})"
        if t == "dict[str, int]":
            pairs = [f"{self.rng.choice(WORDS)}: {self.int_expr(1)}" for _ in range(self.rng.randint(1, 3))]
        else:
            pairs = [f"{self.int_expr(0)}: {self.owned('list[str]')}" for _ in range(self.rng.randint(1, 2))]
        return "{" + ", ".join(pairs) + "}"

    def list_owned(self, t: str) -> str:
        elem = t[5:-1]
        if elem == "str" and self.env.alive("list[Item]") and self.rng.random() < 0.3:
            return f"names({self.rng.choice(self.env.alive('list[Item]'))})"
        if elem == "str" and self.rng.random() < 0.3:
            return self.rng.choice([f"{self.str_read()}.split()", f'{self.str_read()}.split(",")'])
        copies = self.env.alive(t)
        if copies and self.rng.random() < 0.3:
            source = self.rng.choice(copies)
            return f"copy.deepcopy({source})" if elem in OBJECTS else f"{source}.copy()"
        if elem not in OBJECTS and self.rng.random() < 0.15:
            return f"{self.list_read(t)} + {self.list_read(t)}"
        return "[" + ", ".join(self.owned(elem) for _ in range(self.rng.randint(1, 3))) + "]"

    def list_read(self, t: str) -> str:
        return self.rng.choice([*self.env.alive(t), self.list_owned(t)])

    def statement(self, depth: int) -> None:
        kinds = [self.new_var, self.new_var, self.reassign, self.mutate, self.mutate, self.move, self.move, self.show]
        kinds += [self.borrow, self.swap, self.narrow, self.rewritten]
        if depth > 0:
            kinds += [self.if_stmt, self.range_loop, self.each_loop, self.while_loop, self.zip_loop]
            kinds += [self.try_stmt, self.try_stmt, self.even_loop]
        self.rng.choice(kinds)(depth)

    def new_var(self, depth: int) -> None:
        t = self.rng.choice([*TYPES, "list[int]", "list[str]", "list[Item]", "Shape", "list[Shape]"])
        name = self.fresh()
        if t in ANNOTATED:
            self.emit(f"{name}: {t} = {self.owned(t)}")
        elif t.startswith("list") and self.rng.random() < 0.3:
            self.emit(f"{name}: {t} = []")
        elif t.startswith("dict") and self.rng.random() < 0.3:
            self.emit(f"{name}: {t} = {{}}")
        else:
            self.emit(f"{name} = {self.owned(t)}")
        self.bind(name, t)

    def reassign(self, depth: int) -> None:
        t = self.rng.choice(TYPES)
        names = [n for n, v in self.env.vars.items() if v.type == t and n not in self.env.frozen]
        name = self.pick(names)
        if name is None:
            return
        self.emit(f"{name} = {self.owned(t)}")
        if self.env.vars[name].level == self.env.level:
            self.env.vars[name].alive = True

    def mutate(self, depth: int) -> None:
        lists = [self.mutate_list] * 3
        options = [self.mutate_int, *lists, self.mutate_str, self.mutate_item, self.mutate_dict, self.mutate_dict]
        options += [self.mutate_shape, self.mutate_shape, self.mutate_box]
        self.rng.choice(options)()

    def mutate_shape(self) -> None:
        name = self.pick_mutable("Shape")
        if name:
            self.change_object(name, [f"{name}.grow({self.int_expr(1)})", f"{name}.size = {self.int_expr(1)}"])

    def change_object(self, name: str, changes: list[str]) -> None:
        self.emit(self.rng.choice([*changes, f"{name}.name += {self.str_read()}"]))

    def mutate_box(self) -> None:
        t = self.rng.choice(BOXES)
        name = self.pick_mutable(t)
        if name:
            value = self.owned("int" if t == "Box[int]" else "str")
            forms = [f"{name}.put({value})", f"{name}.value = {value}"]
            if t == "Tagged[str]":
                forms.append(f"{name}.tag += {self.str_read()}")
            self.emit(self.rng.choice(forms))

    def narrow(self, depth: int) -> None:
        shape = self.pick_alive("Shape")
        if shape and self.rng.random() < 0.4:
            self.block(f"if isinstance({shape}, Square):", [f"print({shape}.area(), {shape}.name)"])
            return
        t = self.rng.choice(["int | None", "str | None"])
        name = self.pick_alive(t)
        if name:
            use = f"{name} + 1" if t == "int | None" else f"{name} + {self.str_read()}"
            self.block(f"if {name} is not None:", [f"print({use})"])

    def mutate_int(self) -> None:
        name = self.pick_mutable("int")
        if name:
            self.emit(f"{name} = ({name} + {self.int_expr(1)}) % 1009")

    def mutate_str(self) -> None:
        name = self.pick_mutable("str")
        if name:
            self.emit(self.rng.choice([f"{name} += {self.str_read()}", f"{name} *= {self.int_expr(1)} % 3"]))

    def mutate_item(self) -> None:
        name = self.pick_mutable("Item")
        if name:
            self.emit(self.rng.choice([f"bump({name}, {self.int_expr(1)})", f"{name}.n = {self.int_expr(1)}"]))

    def mutate_dict(self) -> None:
        t = self.rng.choice(["dict[str, int]", "dict[int, list[str]]"])
        name = self.pick_mutable(t)
        if name is None:
            return
        if t == "dict[str, int]":
            k = self.str_read()
            forms = [f"{name}[{k}] = {name}.get({k}, 0) + {self.int_expr(1)}", f"{name}[{k}] = {self.int_expr(1)}"]
            forms += [f"print({name}.setdefault({k}, {self.int_expr(1)}))", f"{name}.setdefault({k}, len({name}))"]
            guarded = [f"del {name}[{k}]", f"{name}[{k}] += 1", f"print({name}.pop({k}))", f"print({name}[{k}])"]
        else:
            k = self.int_expr(0)
            forms = [f"{name}[{k}] = {self.owned('list[str]')}", f"{name}.setdefault({k}, {self.owned('list[str]')})"]
            forms.append(f"{name}.setdefault({k}, []).append({self.str_owned()})")
            guarded = [f"{name}[{k}].append({self.str_owned()})", f"del {name}[{k}]", f"print({name}[{k}])"]
        others = self.env.alive(t) if self.env.wild or t == "dict[str, int]" else []
        forms.append(f"{name}.update({self.rng.choice([*others, self.dict_owned(t)])})")
        if self.rng.random() < 0.5:
            self.block(f"if {k} in {name}:", [self.rng.choice(guarded)])
        else:
            self.emit(self.rng.choice(forms))

    def mutate_list(self) -> None:
        t = self.rng.choice(["list[int]", "list[str]", "list[Item]"])
        name = self.pick_mutable(t)
        if name is None:
            return
        elem = t[5:-1]
        forms = [f"{name}.append({self.owned(elem)})", f"{name}.insert({self.int_expr(1)}, {self.owned(elem)})"]
        if elem == "Item":
            made = f"[{self.owned(elem)}, {self.owned(elem)}]"
            forms.append(self.rng.choice([f"{name}.extend({made})", f"{name} += {made}"]))
        if elem == "int":
            forms.append(f"push({name}, {self.int_expr(1)})")
        if elem != "Item":
            others = [n for n in self.env.alive(t) if n != name]
            forms += [
                f"{name} += {self.rng.choice([*others, name, self.list_owned(t)])}",
                f"{name} *= {self.int_expr(1)} % 3",
            ]
        field = ".name" if elem == "Item" else ""
        guarded = [f"print({name}.pop(){field})", f"print({name}.pop({self.int_expr(1)} % len({name})){field})"]
        if elem != "Item":
            guarded.append(f"{name}[{self.int_expr(1)} % len({name})] = {self.owned(elem)}")
        if self.rng.random() < 0.4:
            self.block(f"if len({name}) > 0:", [self.rng.choice(guarded)])
        else:
            self.emit(self.rng.choice(forms))

    def move(self, depth: int) -> None:
        t = self.rng.choice(["str", "list[int]", "list[str]", "Item", "list[Item]", *TYPES[8:]])
        source = self.pick(self.env.movable(t))
        if source is None:
            return
        name = self.fresh()
        if t == "list[int]" and self.rng.random() < 0.5:
            self.emit(f"{name} = take({source})")
            self.bind(name, "int")
        else:
            self.emit(f"{name}: {t} = {source}" if t in ANNOTATED else f"{name} = {source}")
            self.bind(name, t)
        self.env.vars[source].alive = False
        self.env.moved.add(source)

    def borrow(self, depth: int) -> None:
        t = self.rng.choice(["list[str]", "list[Item]", "Item", "list[Shape]"])
        source = self.pick_alive(t)
        if source is None:
            return
        name = self.fresh("b")
        guarded = t != "Item"
        with self.indented(f"if len({source}) > 0:" if guarded else None):
            self.emit(
                f"{name} = {source}[{self.int_expr(1)} % len({source})]" if guarded else f"{name} = {source}.name"
            )
            if self.env.wild:
                self.statement(0)
            self.emit(self.use_borrow(name, t[5:-1] if guarded else "str"))

    def use_borrow(self, name: str, elem: str) -> str:
        reads = {"str": f"print({name}, len({name}))", "Item": f"print({name}.name, label({name}))"}
        uses = [reads.get(elem, f"print({name}.name, {name}.area())")]
        if self.env.wild:
            copy = f"str({name})" if elem == "str" else f"copy.deepcopy({name})"
            uses += [f"{self.fresh()} = {name}", f"{self.fresh()} = {copy}"]
            changes = {"str": [f"{name} += {self.str_read()}"], "Item": [f"bump({name}, 1)", f"{name}.n = 0"]}
            uses += changes.get(elem, [f"{name}.grow(1)", f"{name}.size = 0"])
        return self.rng.choice(uses)

    def swap(self, depth: int) -> None:
        t = self.rng.choice(TYPES)
        if t.startswith("list") and self.rng.random() < 0.6:
            xs = self.pick_mutable(t)
            if xs is None:
                return
            i, j = self.fresh("j"), self.fresh("j")
            picks = [f"{i} = {self.int_expr(1)} % len({xs})", f"{j} = {self.int_expr(1)} % len({xs})"]
            self.block(f"if len({xs}) > 1:", [*picks, f"{xs}[{i}], {xs}[{j}] = {xs}[{j}], {xs}[{i}]"])
            return
        names = self.env.mutable(t)
        if len(names) >= 2:
            a, b = self.rng.sample(names, 2)
            self.emit(f"{a}, {b} = {b}, {a}")

    def rewritten(self, depth: int) -> None:
        counts, groups = self.pick_alive("dict[str, int]"), self.pick_alive("dict[int, list[str]]")
        forms = [f"print(list(each([{self.int_expr(1)}, {self.int_expr(1)}])))"]
        if counts:
            forms += [f"print(sorted({counts}.values(), key=lambda v: -v), list({counts}.items()))"]
            forms += [f"print(dict({counts}.items()), sorted({counts}.items(), key=lambda kv: kv[1]))"]
        if groups:
            forms += [f"print(sorted({groups}.keys(), key=lambda k: -k), [len(v) for v in {groups}.values()])"]
        items = self.pick_alive("list[Item]")
        if self.env.wild and groups:
            forms += [f"print(sorted({groups}.values(), key=len))", f"print(max({groups}.values(), key=len))"]
            forms += [f"print(list({groups}.values()), dict({groups}.items()))"]
        if self.env.wild and items:
            forms += [f"print(list({items}), max({items}, key=lambda it: it.n))"]
        self.emit(self.rng.choice(forms))

    def show(self, depth: int) -> None:
        parts = [self.int_expr(2), self.bool_expr(1), self.str_read()]
        for t in ("list[int]", "list[str]", "dict[str, int]", "dict[int, list[str]]", "Item", "list[Item]", *TYPES[8:]):
            parts += self.env.alive(t)
        parts += self.labels()
        chosen = self.rng.sample(parts, k=min(len(parts), self.rng.randint(1, 3)))
        self.emit(f"print({', '.join(chosen)})")

    def nested(self, depth: int, header: str, enter_loop: bool, prelude: tuple[str, ...] | list[str] = ()) -> None:
        with self.indented(header):
            for line in prelude:
                self.emit(line)
            before = self.snapshot()
            self.env.level += enter_loop
            start = len(self.lines)
            for _ in range(self.rng.randint(1, 3)):
                self.statement(depth - 1)
            if len(self.lines) == start:
                self.emit("pass")
            self.env.level -= enter_loop
        self.merge(before)

    def snapshot(self) -> dict[str, Var]:
        return {n: Var(v.type, v.level, v.alive) for n, v in self.env.vars.items()}

    def merge(self, before: dict[str, Var]) -> None:
        merged = {}
        for name, old in before.items():
            now = self.env.vars[name]
            merged[name] = Var(old.type, old.level, old.alive and now.alive)
        self.env.vars = merged

    def if_stmt(self, depth: int) -> None:
        self.nested(depth, f"if {self.bool_expr(1)}:", enter_loop=False)
        if self.rng.random() < 0.5:
            after_then = self.snapshot()
            self.nested(depth, "else:", enter_loop=False)
            self.merge(after_then)

    def range_loop(self, depth: int) -> None:
        name = self.fresh("i")
        self.env.loop_vars[name] = "int"
        low, high = self.rng.randint(-2, 2), self.rng.randint(0, 4)
        source = self.rng.choice([f"range({high})", f"reversed(range({low}, {high}))"])
        self.nested(depth, f"for {name} in {source}:", enter_loop=True)
        del self.env.loop_vars[name]
        self.else_print()

    def try_stmt(self, depth: int) -> None:
        with self.indented("try:"):
            before, moved = self.snapshot(), set(self.env.moved)
            count = self.rng.randint(1, 3)
            at = self.rng.randint(0, count)
            for i in range(count + 1):
                if i == at:
                    self.emit(self.raising())
                if i < count:
                    self.statement(depth - 1)
        for name in (self.env.moved - moved) & before.keys():
            before[name].alive = False
        self.merge(before)
        after_try = self.snapshot()
        error = self.fresh("e")
        self.nested(depth, f"except {CAUGHT} as {error}:", False, [f'print("caught", {error})'])
        self.merge(after_try)
        self.else_print()

    def raising(self) -> str:
        n = self.int_expr(1)
        forms = [f"print({n} // ({self.int_expr(1)} % 3))", f"print(checked(abs({n}) * 3))"]
        forms.append(f"if {self.bool_expr(0)}:\n{'    ' * (self.indent + 1)}raise Oops({self.str_read()})")
        lists, tables = self.env.alive("list[int]") + self.env.alive("list[str]"), self.env.alive("dict[str, int]")
        if lists:
            forms.append(f"print({self.rng.choice(lists)}[{n}])")
        if tables:
            forms.append(f"print({self.rng.choice(tables)}[{self.str_read()}])")
        return self.rng.choice(forms)

    def even_loop(self, depth: int) -> None:
        xs = self.pick_alive("list[int]")
        if xs is None:
            return
        name = self.fresh("x")
        self.frozen_loop(f"for {name} in evens({xs}):", xs, lambda: self.emit(f"print({name}, {name} // 2)"))

    def else_print(self) -> None:
        if self.rng.random() < 0.3:
            self.block("else:", [f"print({self.int_expr(1)})"])

    def while_loop(self, depth: int) -> None:
        counter = self.fresh("w")
        self.emit(f"{counter} = 0")
        prelude = [f"{counter} += 1"]
        if self.rng.random() < 0.3:
            prelude += [f"if {self.bool_expr(0)}:", f"    {self.rng.choice(['break', 'continue'])}"]
        self.nested(depth, f"while {counter} < {self.rng.randint(0, 4)}:", True, prelude)
        self.else_print()

    def zip_loop(self, depth: int) -> None:
        first, second = (self.pick_alive(self.rng.choice(["list[int]", "list[str]"])) for _ in range(2))
        if first is None or second is None:
            return
        a, b = self.fresh("a"), self.fresh("b")
        with self.indented(f"for {a}, {b} in zip({first}, {second}, strict=False):"):
            self.env.frozen |= {first, second}
            self.emit(f"print({a}, {b})")
            self.env.frozen -= {first, second}

    def each_loop(self, depth: int) -> None:
        t = self.rng.choice(["list[int]", "list[str]", "list[Item]", "list[Shape]", "str", *TYPES[6:8]])
        items = self.pick_alive(t)
        if items is None:
            return
        name = self.fresh("x")
        if t.startswith("dict"):
            self.key_loop(name, items, t)
            return
        if t == "str":
            self.char_loop(name, items)
            return
        index = self.fresh("j")
        headers = [f"for {name} in {items}:", f"for {name} in reversed({items}):"]
        header = self.rng.choice([*headers, f"for {index}, {name} in enumerate({items}, 1):"])
        if "enumerate" in header:
            self.env.loop_vars[index] = "int"
        self.frozen_loop(header, items, lambda: self.loop_body(name, t[5:-1]))
        self.env.loop_vars.pop(index, None)

    def frozen_loop(self, header: str, collection: str, body: Callable[[], None]) -> None:
        with self.indented(header):
            self.env.frozen.add(collection)
            body()
            if self.env.wild:
                self.statement(0)
            self.env.frozen.discard(collection)

    def block(self, header: str, lines: list[str]) -> None:
        with self.indented(header):
            for line in lines:
                self.emit(line)

    @contextmanager
    def indented(self, header: str | None) -> Generator[None]:
        if header is not None:
            self.emit(header)
            self.indent += 1
        yield
        if header is not None:
            self.indent -= 1

    def key_loop(self, name: str, table: str, t: str) -> None:
        values = t == "dict[int, list[str]]" and self.rng.random() < 0.5
        if values:
            line = self.rng.choice([f"{name}.append({self.str_owned()})", f"print({name}, len({name}))"])
        elif t == "dict[str, int]":
            line = self.rng.choice([f"{table}[{name}] += 1", f"print({name}, {table}[{name}])"])
        else:
            line = f"print({name}, {table}[{name}])"
        header = f"for {name} in {table}.values():" if values else f"for {name} in {table}:"
        self.frozen_loop(header, table, lambda: self.emit(line))

    def char_loop(self, name: str, text: str) -> None:
        line = f"print({name}, {name} + {self.str_read()}, {name} == {self.rng.choice(WORDS)})"
        self.frozen_loop(f"for {name} in {text}:", text, lambda: self.emit(line))

    def loop_body(self, name: str, elem: str) -> None:
        if elem == "int":
            self.env.loop_vars[name] = "int"
            self.emit(f"print({name}, {self.int_expr(1)})")
            del self.env.loop_vars[name]
        elif elem == "str":
            self.emit(f"print({name}, len({name}), {name} + {self.str_read()})")
        elif elem == "Shape":
            grown = f"{name}.grow({self.rng.randint(-5, 5)})"
            changes = [f"print({name}.name, {name}.area(), isinstance({name}, Square))", grown]
            self.emit(self.rng.choice(changes))
        elif self.rng.random() < 0.5:
            self.emit(f"print({name}.name, {name}.n, label({name}))")
        else:
            changes = [f"bump({name}, {self.int_expr(1)})", f"{name}.n = ({name}.n + {self.int_expr(1)}) % 1009"]
            self.change_object(name, changes)


def generate(seed: int, wild: bool = False, kind: str = "mixed") -> str:
    if kind == "classic" or (kind == "mixed" and seed % 2 == 0):
        return Generator(seed, wild).program()
    return Modern(seed, wild).program()


def check(code: str, workdir: Path) -> str | None:
    try:
        driver.check(code)
    except (CompileError, InternalError) as e:
        return f"rejected: {e}"
    expected = run_cpython(code)
    if expected.returncode not in (0, 1) or (expected.returncode == 1 and not RAISED.search(expected.stderr)):
        return f"cpython failed:\n{expected.stderr}"
    got = run_native(code, workdir)
    if got.returncode != PANIC.get(expected.returncode):
        return f"native exit {got.returncode}, cpython exit {expected.returncode}:\n{got.stderr[-2000:]}"
    if got.stdout != expected.stdout:
        return f"output differs:\n--- cpython\n{expected.stdout}--- native\n{got.stdout}"
    return None


def broken_fix(code: str, e: CompileError) -> str | None:
    fixed, _ = apply_fixes(code, e.diagnostics, unsafe=True)
    try:
        ast.parse(fixed)
    except SyntaxError as bad:
        return f"a fix gives code Python cannot parse: {bad}\n{e}"
    return None


def check_wild(code: str, workdir: Path) -> str | None:
    try:
        driver.check(code)
    except CompileError as e:
        return broken_fix(code, e)
    except InternalError as e:
        return f"internal error: {e}"
    got = run_native(code, workdir)
    if got.returncode not in (0, 101):
        return f"accepted but unsafe, exit {got.returncode}:\n{got.stderr[-2000:]}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="generate random typethon programs and compare them with CPython")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=Path("build/fuzz"))
    parser.add_argument("--wild", action="store_true", help="break the ownership rules; accepted programs must be safe")
    parser.add_argument(
        "--kind", choices=["mixed", "classic", "modern"], default="mixed", help="even seeds are classic"
    )
    args = parser.parse_args()
    run = check_wild if args.wild else check
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for seed in range(args.seed, args.seed + args.count):
            code = generate(seed, args.wild, args.kind)
            problem = run(code, Path(tmp))
            if problem:
                failures += 1
                args.out.mkdir(parents=True, exist_ok=True)
                (args.out / f"seed{seed}.py").write_text(code)
                print(f"seed {seed}: {problem.splitlines()[0]}")
    print(f"{args.count - failures}/{args.count} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())


FORMATS_PER_FUNCTION = 50
FORMAT_VALUES = {
    "int": ["0", "7", "-42", "1234567", "-9223372036854775807", "-9223372036854775808", "255", "65", "100000"],
    "float": ["0.0", "-0.0", "3.14159", "-2.5", "1e22", "1.5e-7", "123456.789", "0.5", "1e300 * 1e10", "9.995"],
    "str": ["'héllo'", "''", "'ab'", "'日本'"],
}


def format_spec(rng: random.Random) -> str:
    spec = ""
    if rng.random() < 0.3:
        spec += rng.choice(["*", "é", "0", " ", "日"]) + rng.choice("<>^=")
    elif rng.random() < 0.3:
        spec += rng.choice("<>^=")
    if rng.random() < 0.3:
        spec += rng.choice("+- ")
    if rng.random() < 0.2:
        spec += "#"
    if rng.random() < 0.2:
        spec += "0"
    if rng.random() < 0.5:
        spec += str(rng.choice([rng.randint(0, 20), rng.randint(0, 400)])) if rng.random() < 0.97 else "9" * 20
    if rng.random() < 0.2:
        spec += rng.choice(",_")
    if rng.random() < 0.5:
        spec += "." + (str(rng.choice([rng.randint(0, 17), rng.randint(0, 400)])) if rng.random() < 0.97 else "9" * 20)
    if rng.random() < 0.5:
        spec += rng.choice("bcdeEfFgGosxX%s")
    return spec


def format_program(seed: int, count: int = 300) -> str:
    rng = random.Random(seed)
    lines: list[str] = []
    while len(lines) < count:
        kind = rng.choice(["int", "float", "float", "str"])
        value = rng.choice(FORMAT_VALUES[kind])
        spec = format_spec(rng)
        try:
            format(eval(value), spec)
            parse(spec, kind)
        except (ValueError, OverflowError):
            continue
        if spec.endswith("c") and kind == "int" and not 0 <= int(value) <= 0x10FFFF:
            continue
        lines.append(f'    print({len(lines)}, f"[{{{value}:{spec}}}]")')
    parts = [lines[i : i + FORMATS_PER_FUNCTION] for i in range(0, len(lines), FORMATS_PER_FUNCTION)]
    funcs = "".join(f"def part{k}() -> None:\n" + "\n".join(part) + "\n\n\n" for k, part in enumerate(parts))
    calls = "".join(f"    part{k}()\n" for k in range(len(parts)))
    return funcs + "def main() -> None:\n" + calls + GUARD
