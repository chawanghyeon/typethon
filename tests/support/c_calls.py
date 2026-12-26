import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from typethon.diagnostics.errors import arguments_in

RUNTIME = Path(__file__).parents[2] / "src" / "typethon" / "runtime"
WHOLE = re.compile(
    r"^(?:static |inline |_Noreturn |__attribute__\(\([^;{}]*?\)\) )+"
    r"[\w ]+?[ *]+(\w+)\(([^;{}]*?)\) \{((?:[^\n]*\}$)|(?:.*?^\}))",
    re.MULTILINE | re.DOTALL,
)
BRACKETS = "([{", ")]}"
CALL = re.compile(r"\b(\w+)\(")


@dataclass(frozen=True)
class Function:
    file: str
    params: tuple[str, ...]
    names: tuple[str, ...]
    body: str

    def text(self) -> str:
        return ", ".join(map(" ".join, zip(self.params, self.names, strict=True))) + self.body


def calls(text: str) -> Iterator[tuple[str, list[str]]]:
    for call in CALL.finditer(text):
        depth = 0
        for at in range(call.end() - 1, len(text)):
            depth += (text[at] == "(") - (text[at] == ")")
            if depth == 0:
                yield call[1], arguments_in(text[call.end() : at], *BRACKETS)
                break


def functions(text: str, file: str = "") -> dict[str, Function]:
    found = {}
    for name, params, body in WHOLE.findall(text):
        written = arguments_in(params.replace("\n", " "), *BRACKETS)
        types = tuple(re.sub(r"\s*\b\w+$", "", part) for part in written)
        names = tuple(re.sub(r"^.*?(\w+)$", r"\1", part) for part in written)
        found[name] = Function(file, types, names, body)
    return found


@cache
def runtime_functions() -> Mapping[str, Function]:
    found: dict[str, Function] = {}
    for path in sorted(RUNTIME.rglob("*.h")):
        found |= functions(path.read_text(), str(path.relative_to(RUNTIME)))
    return found


def callers(known: Mapping[str, Function], start: set[str], through: Collection[str] = ()) -> set[str]:
    named = {name: {call for call, _ in calls(f.body)} for name, f in known.items() if name not in through}
    found = start.difference(through)
    while more := {name for name, called in named.items() if name not in found and called & found}:
        found |= more
    return found


def handed_on(known: Mapping[str, Function], takers: set[str]) -> set[tuple[str, int]]:
    given = {name: [(call, args) for call, args in calls(f.body)] for name, f in known.items()}
    found = {(taker, 0) for taker in takers}
    size = 0
    while size != len(found):
        size = len(found)
        for name, sites in given.items():
            for call, args in sites:
                passed = {
                    known[name].names.index(a)
                    for i, a in enumerate(args)
                    if (call, i) in found and a in known[name].names
                }
                found |= {(name, i) for i in passed}
    return found
