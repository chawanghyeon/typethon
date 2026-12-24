import random
import re
from dataclasses import dataclass, field

WORDS = ['"a"', '"bc"', '"x y"', '"Q"', '"zz"']
RISK_SHARE = 0.5
CHOICE = re.compile(r"<<(.+?)>>")
TOKEN = re.compile(r"\$([a-z]\w*)|PFX|KEY|NUM|WORD|INTS|SET")
HEADER = """from __future__ import annotations

import copy
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")


@dataclass
class Item:
    name: str
    n: int


"""
ASYNC_HEADER = HEADER.replace("import copy\n", "import asyncio\nimport copy\n")
MODEL_HEADER = "from pydantic import BaseModel, Field, ValidationError\n\n\n"
ASYNC_GUARD = '\n\nif __name__ == "__main__":\n    asyncio.run(main())\n'


MODULE_VALUE = re.compile(r"^(PFX_\w+)(?:: [^=\n]+)? = ", re.MULTILINE)


@dataclass(frozen=True)
class Lines:
    text: tuple[str, ...]
    need: tuple[str, ...] = ()


def lines(*text: str, need: tuple[str, ...] = ()) -> Lines:
    return Lines(text, need)


@dataclass
class Ctx:
    rng: random.Random
    p: str
    wild: bool
    count: int = 0
    extra: list[str] = field(default_factory=list)

    def fresh(self, prefix: str) -> str:
        self.count += 1
        return f"{prefix}{self.count}"

    def num(self) -> str:
        return str(self.rng.randint(0, 9))

    def word(self) -> str:
        return self.rng.choice(WORDS)

    def key(self) -> str:
        return self.rng.choice(['"k0"', '"k1"'])

    def items(self) -> str:
        return ", ".join(self.num() for _ in range(self.rng.randint(1, 3)))

    def token(self, found: re.Match[str], names: dict[str, str]) -> str:
        word = found.group(0)
        if word.startswith("$"):
            if word not in names:
                names[word] = self.fresh(found.group(1))
            return names[word]
        makers = {"PFX": lambda: self.p, "KEY": self.key, "NUM": self.num, "WORD": self.word}
        makers |= {"INTS": lambda: "[" + self.items() + "]", "SET": lambda: "{" + self.items() + "}"}
        return makers[word]()

    def fill(self, text: str, names: dict[str, str]) -> str:
        chosen = CHOICE.sub(lambda found: self.rng.choice(found.group(1).split("|")), text)
        return TOKEN.sub(lambda found: self.token(found, names), chosen.replace("ITEM", "Item(WORD, NUM)"))

    def expand(self, spec: Lines) -> list[str]:
        names: dict[str, str] = {}
        for top in spec.need:
            if top not in self.extra:
                self.extra.append(top)
        return [self.fill(line, names) for line in spec.text]


@dataclass
class Parts:
    top: str
    safe: list[Lines]
    risky: list[Lines]
    tail: Lines
    start: tuple[str, ...] = ()


@dataclass
class Scenario:
    top: str
    call: str


def build(c: Ctx, parts: Parts) -> list[str]:
    body = [c.fill(line, {}) for line in parts.start]
    for _ in range(c.rng.randint(4, 7)):
        pool = parts.risky if c.wild and parts.risky and c.rng.random() < RISK_SHARE else parts.safe
        body += c.expand(c.rng.choice(pool))
    return [*body, *c.expand(parts.tail)]


def scenario(c: Ctx, parts: Parts, is_async: bool = False) -> Scenario:
    keyword = "async def" if is_async else "def"
    shared = ", ".join(MODULE_VALUE.findall(parts.top)).replace("PFX", c.p)
    body = [*([f"global {shared}"] if shared else []), *build(c, parts)]
    run = [f"{keyword} {c.p}_run() -> None:", *("    " + line for line in body)]
    top = (parts.top + "".join(c.extra)).replace("PFX", c.p)
    call = f"await {c.p}_run()" if is_async else f"{c.p}_run()"
    return Scenario(top + "\n\n" + "\n".join(run) + "\n", call)
