import argparse
import random
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from typethon import driver
from typethon.errors import CompileError
from typethon.format_spec import parse

HEADER = """from __future__ import annotations

import copy
from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Item:
    name: str
    n: int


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
FOOTER = '\n\nif __name__ == "__main__":\n    main()\n'
TYPES = ["int", "str", "list[int]", "list[str]", "Item", "list[Item]", "dict[str, int]", "dict[int, list[str]]"]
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
    level: int = 0
    wild: bool = False

    def alive(self, t: str) -> list[str]:
        return [n for n, v in self.vars.items() if v.type == t and (v.alive or self.wild)]

    def movable(self, t: str) -> list[str]:
        ok = [n for n in self.alive(t) if self.vars[n].level == self.level and n not in self.frozen]
        return self.alive(t) if self.wild else ok

    def mutable(self, t: str) -> list[str]:
        return [n for n in self.alive(t) if n not in self.frozen or self.wild]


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
        return HEADER + "\n".join(self.lines) + FOOTER

    def fresh(self, prefix: str = "v") -> str:
        self.count += 1
        return f"{prefix}{self.count}"

    def emit(self, line: str) -> None:
        self.lines.append("    " * self.indent + line)

    def pick(self, options: list[str]) -> str | None:
        return self.rng.choice(options) if options else None

    def int_expr(self, depth: int) -> str:
        leaves = [str(self.rng.randint(-20, 20)), *self.env.alive("int"), *self.loop_ints()]
        lists = self.env.alive("list[int]")
        items = self.env.alive("Item")
        if lists:
            xs = self.rng.choice(lists)
            leaves += [f"len({xs})", f"total({xs})"]
        if items:
            leaves.append(f"{self.rng.choice(items)}.n")
        if depth <= 0 or self.rng.random() < 0.4:
            return self.rng.choice(leaves)
        return self.int_compound(depth - 1, lists)

    def loop_ints(self) -> list[str]:
        return [n for n, t in self.env.loop_vars.items() if t == "int"]

    def int_compound(self, depth: int, lists: list[str]) -> str:
        a, b = self.int_expr(depth), self.int_expr(depth)
        forms = [f"({a} + {b}) % 1009", f"({a} * {b}) % 1009", f"{a} - {b}", f"{a} // ({b} % 7 + 1)"]
        forms += [f"abs({a})", f"min({a}, {b})", f"max({a}, {b})", f"({a} if {self.bool_expr(0)} else {b})"]
        if lists:
            xs = self.rng.choice(lists)
            forms.append(f"({xs}[{a} % len({xs})] if len({xs}) > 0 else {b})")
        return f"({self.rng.choice(forms)})"

    def bool_expr(self, depth: int) -> str:
        a, b = self.int_expr(depth), self.int_expr(depth)
        forms = [f"{a} < {b}", f"{a} == {b}", f"{a} >= {b}"]
        strs = self.env.alive("str")
        if strs:
            s = self.rng.choice(strs)
            forms += [f"{s} == {self.rng.choice(WORDS)}", f"len({s}) > {self.rng.randint(0, 3)}"]
        if depth > 0:
            forms += [f"not ({self.bool_expr(depth - 1)})", f"{self.bool_expr(0)} and {self.bool_expr(0)}"]
        return self.rng.choice(forms)

    def str_read(self) -> str:
        options = [*WORDS, *self.env.alive("str")]
        items = self.env.alive("Item")
        if items:
            options.append(f"{self.rng.choice(items)}.name")
        return self.rng.choice(options)

    def str_owned(self) -> str:
        forms = [self.rng.choice(WORDS), f"{self.str_read()} + {self.str_read()}", f"str({self.int_expr(1)})"]
        forms += [f"{self.str_read()} * ({self.int_expr(1)} % 4)", f"make({self.rng.choice(WORDS)}, 0).name"]
        items = self.env.alive("Item")
        if items:
            forms.append(f"label({self.rng.choice(items)})")
        return self.rng.choice(forms + self.str_parts())

    def str_parts(self) -> list[str]:
        s, a, b = self.str_read(), self.int_expr(1), self.int_expr(1)
        forms = [f"{s}[{a}:{b}]", f"{s}[:{a}]", f"{s}[{a}:]", f"{s}.strip()", f"{s}.rstrip({self.str_read()})"]
        forms.append(f"({s}[{a} % len({s})] if len({s}) > 0 else {self.rng.choice(WORDS)})")
        strs = self.env.alive("list[str]")
        if strs:
            forms.append(f"{self.rng.choice(WORDS)}.join({self.rng.choice(strs)})")
        return forms

    def owned(self, t: str) -> str:
        if t == "int":
            return self.int_expr(2)
        if t == "str":
            return self.str_owned()
        if t == "Item":
            return f"make({self.str_owned()}, {self.int_expr(1)})"
        if t.startswith("dict"):
            return self.dict_owned(t)
        return self.list_owned(t)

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
            return f"copy.deepcopy({source})" if elem == "Item" else f"{source}.copy()"
        if elem != "Item" and self.rng.random() < 0.15:
            return f"{self.list_read(t)} + {self.list_read(t)}"
        return "[" + ", ".join(self.owned(elem) for _ in range(self.rng.randint(1, 3))) + "]"

    def list_read(self, t: str) -> str:
        return self.rng.choice([*self.env.alive(t), self.list_owned(t)])

    def statement(self, depth: int) -> None:
        kinds = [self.new_var, self.new_var, self.reassign, self.mutate, self.mutate, self.move, self.move, self.show]
        kinds += [self.borrow, self.swap]
        if depth > 0:
            kinds += [self.if_stmt, self.range_loop, self.each_loop, self.while_loop]
        self.rng.choice(kinds)(depth)

    def new_var(self, depth: int) -> None:
        t = self.rng.choice([*TYPES, "list[int]", "list[str]", "list[Item]"])
        name = self.fresh()
        if t.startswith("list") and self.rng.random() < 0.3:
            self.emit(f"{name}: {t} = []")
        elif t.startswith("dict") and self.rng.random() < 0.3:
            self.emit(f"{name}: {t} = {{}}")
        else:
            self.emit(f"{name} = {self.owned(t)}")
        self.env.vars[name] = Var(t, self.env.level)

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
        self.rng.choice(options)()

    def mutate_int(self) -> None:
        name = self.pick(self.env.mutable("int"))
        if name:
            self.emit(f"{name} = ({name} + {self.int_expr(1)}) % 1009")

    def mutate_str(self) -> None:
        name = self.pick(self.env.mutable("str"))
        if name:
            self.emit(self.rng.choice([f"{name} += {self.str_read()}", f"{name} *= {self.int_expr(1)} % 3"]))

    def mutate_item(self) -> None:
        name = self.pick(self.env.mutable("Item"))
        if name:
            self.emit(self.rng.choice([f"bump({name}, {self.int_expr(1)})", f"{name}.n = {self.int_expr(1)}"]))

    def mutate_dict(self) -> None:
        t = self.rng.choice(["dict[str, int]", "dict[int, list[str]]"])
        name = self.pick(self.env.mutable(t))
        if name is None:
            return
        if t == "dict[str, int]":
            k = self.str_read()
            forms = [f"{name}[{k}] = {name}.get({k}, 0) + {self.int_expr(1)}", f"{name}[{k}] = {self.int_expr(1)}"]
            guarded = [f"del {name}[{k}]", f"{name}[{k}] += 1", f"print({name}.pop({k}))", f"print({name}[{k}])"]
        else:
            k = self.int_expr(0)
            forms = [f"{name}[{k}] = {self.owned('list[str]')}"]
            guarded = [f"{name}[{k}].append({self.str_owned()})", f"del {name}[{k}]", f"print({name}[{k}])"]
        if self.rng.random() < 0.5:
            self.emit(f"if {k} in {name}:")
            self.indent += 1
            self.emit(self.rng.choice(guarded))
            self.indent -= 1
        else:
            self.emit(self.rng.choice(forms))

    def mutate_list(self) -> None:
        t = self.rng.choice(["list[int]", "list[str]", "list[Item]"])
        name = self.pick(self.env.mutable(t))
        if name is None:
            return
        elem = t[5:-1]
        forms = [f"{name}.append({self.owned(elem)})", f"{name}.insert({self.int_expr(1)}, {self.owned(elem)})"]
        if elem == "int":
            forms.append(f"push({name}, {self.int_expr(1)})")
        if elem != "Item":
            others = [n for n in self.env.alive(t) if n != name]
            forms += [
                f"{name} += {self.rng.choice([*others, self.list_owned(t)])}",
                f"{name} *= {self.int_expr(1)} % 3",
            ]
        field = ".name" if elem == "Item" else ""
        guarded = [f"print({name}.pop(){field})", f"print({name}.pop({self.int_expr(1)} % len({name})){field})"]
        if elem != "Item":
            guarded.append(f"{name}[{self.int_expr(1)} % len({name})] = {self.owned(elem)}")
        if self.rng.random() < 0.4:
            self.emit(f"if len({name}) > 0:")
            self.indent += 1
            self.emit(self.rng.choice(guarded))
            self.indent -= 1
        else:
            self.emit(self.rng.choice(forms))

    def move(self, depth: int) -> None:
        t = self.rng.choice(["str", "list[int]", "list[str]", "Item", "list[Item]"])
        source = self.pick(self.env.movable(t))
        if source is None:
            return
        if t == "list[int]" and self.rng.random() < 0.5:
            name = self.fresh()
            self.emit(f"{name} = take({source})")
            self.env.vars[name] = Var("int", self.env.level)
        else:
            name = self.fresh()
            self.emit(f"{name} = {source}")
            self.env.vars[name] = Var(t, self.env.level)
        self.env.vars[source].alive = False

    def borrow(self, depth: int) -> None:
        t = self.rng.choice(["list[str]", "list[Item]", "Item"])
        source = self.pick(self.env.alive(t))
        if source is None:
            return
        name = self.fresh("b")
        guarded = t != "Item"
        if guarded:
            self.emit(f"if len({source}) > 0:")
            self.indent += 1
            self.emit(f"{name} = {source}[{self.int_expr(1)} % len({source})]")
        else:
            self.emit(f"{name} = {source}.name")
        elem = t[5:-1] if guarded else "str"
        if self.env.wild:
            self.statement(0)
        self.emit(self.use_borrow(name, elem))
        self.indent -= guarded

    def use_borrow(self, name: str, elem: str) -> str:
        uses = [f"print({name}, len({name}))"] if elem == "str" else [f"print({name}.name, label({name}))"]
        if self.env.wild:
            copy = f"str({name})" if elem == "str" else f"copy.deepcopy({name})"
            uses += [f"{self.fresh()} = {name}", f"{self.fresh()} = {copy}"]
            uses += [f"{name} += {self.str_read()}"] if elem == "str" else [f"bump({name}, 1)", f"{name}.n = 0"]
        return self.rng.choice(uses)

    def swap(self, depth: int) -> None:
        t = self.rng.choice(TYPES)
        if t.startswith("list") and self.rng.random() < 0.6:
            xs = self.pick(self.env.mutable(t))
            if xs is None:
                return
            i, j = self.fresh("j"), self.fresh("j")
            self.emit(f"if len({xs}) > 1:")
            self.indent += 1
            self.emit(f"{i} = {self.int_expr(1)} % len({xs})")
            self.emit(f"{j} = {self.int_expr(1)} % len({xs})")
            self.emit(f"{xs}[{i}], {xs}[{j}] = {xs}[{j}], {xs}[{i}]")
            self.indent -= 1
            return
        names = self.env.mutable(t)
        if len(names) >= 2:
            a, b = self.rng.sample(names, 2)
            self.emit(f"{a}, {b} = {b}, {a}")

    def show(self, depth: int) -> None:
        parts = [self.int_expr(2), self.bool_expr(1), self.str_read()]
        for t in ("list[int]", "list[str]", "dict[str, int]", "dict[int, list[str]]"):
            parts += self.env.alive(t)
        items = self.env.alive("Item")
        if items:
            parts.append(f"label({self.rng.choice(items)})")
        chosen = self.rng.sample(parts, k=min(len(parts), self.rng.randint(1, 3)))
        self.emit(f"print({', '.join(chosen)})")

    def nested(self, depth: int, header: str, enter_loop: bool, prelude: tuple[str, ...] | list[str] = ()) -> None:
        self.emit(header)
        self.indent += 1
        for line in prelude:
            self.emit(line)
        before = {n: Var(v.type, v.level, v.alive) for n, v in self.env.vars.items()}
        self.env.level += enter_loop
        start = len(self.lines)
        for _ in range(self.rng.randint(1, 3)):
            self.statement(depth - 1)
        if len(self.lines) == start:
            self.emit("pass")
        self.env.level -= enter_loop
        self.indent -= 1
        self.merge(before)

    def merge(self, before: dict[str, Var]) -> None:
        merged = {}
        for name, old in before.items():
            now = self.env.vars[name]
            merged[name] = Var(old.type, old.level, old.alive and now.alive)
        self.env.vars = merged

    def if_stmt(self, depth: int) -> None:
        self.nested(depth, f"if {self.bool_expr(1)}:", enter_loop=False)
        if self.rng.random() < 0.5:
            after_then = {n: Var(v.type, v.level, v.alive) for n, v in self.env.vars.items()}
            self.nested(depth, "else:", enter_loop=False)
            self.merge(after_then)

    def range_loop(self, depth: int) -> None:
        name = self.fresh("i")
        self.env.loop_vars[name] = "int"
        self.nested(depth, f"for {name} in range({self.rng.randint(0, 4)}):", enter_loop=True)
        del self.env.loop_vars[name]

    def while_loop(self, depth: int) -> None:
        counter = self.fresh("w")
        self.emit(f"{counter} = 0")
        prelude = [f"{counter} += 1"]
        if self.rng.random() < 0.3:
            prelude += [f"if {self.bool_expr(0)}:", f"    {self.rng.choice(['break', 'continue'])}"]
        self.nested(depth, f"while {counter} < {self.rng.randint(0, 4)}:", True, prelude)

    def each_loop(self, depth: int) -> None:
        t = self.rng.choice(["list[int]", "list[str]", "list[Item]", "str", "dict[str, int]", "dict[int, list[str]]"])
        items = self.pick(self.env.alive(t))
        if items is None:
            return
        name = self.fresh("x")
        if t.startswith("dict"):
            self.key_loop(name, items, t)
            return
        if t == "str":
            self.char_loop(name, items)
            return
        self.emit(f"for {name} in {items}:")
        self.indent += 1
        self.env.frozen.add(items)
        self.loop_body(name, t[5:-1])
        if self.env.wild:
            self.statement(0)
        self.env.frozen.discard(items)
        self.indent -= 1

    def key_loop(self, name: str, table: str, t: str) -> None:
        values = t == "dict[int, list[str]]" and self.rng.random() < 0.5
        self.emit(f"for {name} in {table}.values():" if values else f"for {name} in {table}:")
        self.indent += 1
        self.env.frozen.add(table)
        if values:
            self.emit(self.rng.choice([f"{name}.append({self.str_owned()})", f"print({name}, len({name}))"]))
        elif t == "dict[str, int]":
            self.emit(self.rng.choice([f"{table}[{name}] += 1", f"print({name}, {table}[{name}])"]))
        else:
            self.emit(f"print({name}, {table}[{name}])")
        if self.env.wild:
            self.statement(0)
        self.env.frozen.discard(table)
        self.indent -= 1

    def char_loop(self, name: str, text: str) -> None:
        self.emit(f"for {name} in {text}:")
        self.indent += 1
        self.env.frozen.add(text)
        self.emit(f"print({name}, {name} + {self.str_read()}, {name} == {self.rng.choice(WORDS)})")
        if self.env.wild:
            self.statement(0)
        self.env.frozen.discard(text)
        self.indent -= 1

    def loop_body(self, name: str, elem: str) -> None:
        if elem == "int":
            self.env.loop_vars[name] = "int"
            self.emit(f"print({name}, {self.int_expr(1)})")
            del self.env.loop_vars[name]
        elif elem == "str":
            self.emit(f"print({name}, len({name}), {name} + {self.str_read()})")
        elif self.rng.random() < 0.5:
            self.emit(f"print({name}.name, {name}.n, label({name}))")
        else:
            changes = [f"bump({name}, {self.int_expr(1)})", f"{name}.n = ({name}.n + {self.int_expr(1)}) % 1009"]
            self.emit(self.rng.choice([*changes, f"{name}.name += {self.str_read()}"]))


def check(code: str, workdir: Path) -> str | None:
    try:
        driver.check(code)
    except CompileError as e:
        return f"rejected: {e}"
    source = workdir / "prog.py"
    source.write_text(code)
    expected = subprocess.run([sys.executable, str(source)], check=False, capture_output=True, text=True)
    if expected.returncode != 0:
        return f"cpython failed:\n{expected.stderr}"
    exe = workdir / "prog"
    driver.build(code, exe, sanitize=True, count_allocs=True)
    got = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    if got.returncode != 0:
        return f"native exit {got.returncode}:\n{got.stderr[-2000:]}"
    if got.stdout != expected.stdout:
        return f"output differs:\n--- cpython\n{expected.stdout}--- native\n{got.stdout}"
    return None


def check_wild(code: str, workdir: Path) -> str | None:
    try:
        driver.check(code)
    except CompileError:
        return None
    exe = workdir / "prog"
    driver.build(code, exe, sanitize=True, count_allocs=True)
    got = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    if got.returncode not in (0, 101):
        return f"accepted but unsafe, exit {got.returncode}:\n{got.stderr[-2000:]}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="generate random typethon programs and compare them with CPython")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=Path("build/fuzz"))
    parser.add_argument("--wild", action="store_true", help="break the ownership rules; accepted programs must be safe")
    args = parser.parse_args()
    run = check_wild if args.wild else check
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for seed in range(args.seed, args.seed + args.count):
            code = Generator(seed, args.wild).program()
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
    "int": ["0", "7", "-42", "1234567", "-9223372036854775807", "255", "65", "100000"],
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
        spec += str(rng.randint(0, 20)) if rng.random() < 0.97 else "99999999999999999999"
    if rng.random() < 0.2:
        spec += rng.choice(",_")
    if rng.random() < 0.5:
        spec += "." + (str(rng.randint(0, 17)) if rng.random() < 0.97 else "99999999999999999999")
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
    return funcs + "def main() -> None:\n" + calls + '\n\nif __name__ == "__main__":\n    main()\n'
