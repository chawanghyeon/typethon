import re
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from zlib import crc32

from typethon.codegen.headers import CProgram
from typethon.diagnostics.errors import InternalError

WORD = re.compile(r"[A-Za-z_][\w$]*")
QUOTED = re.compile(r'"(?:\\.|[^"\\\n])*"')
APOSTROPHE = re.compile(r"'(?:\\.|[^'\\\n])+'")
ASSIGNED = re.compile(r" =\s")
STATIC = re.compile(r"static (?:inline )?")
ATTRIBUTE = re.compile(r"__attribute__\(\([^\n]*?\)\) (?=static )")
MACRO_CALL = re.compile(r"[A-Z][A-Z0-9_]*\(.*\)$")
STRUCT = re.compile(r"(?:typedef )?struct ([\w$]+)(?: [\w$]+;| \{)")
RECORD = re.compile(r"static (?:[\w$]+ )*(?:struct|union) \{.*?(?:\n\}|\}(?=[^\n]*$))", re.DOTALL)
GIVEN = r"\((?:[^(){}]|\([^(){}]*\))*\)"
TYPED = r"(?:static|int|PyMODINIT_FUNC) (?:__attribute__\(\(\w+\)\) )?[^=;(]*?(?<![\w$])"
FUNCTION = re.compile(rf"{TYPED}([\w$]+){GIVEN}(?: \w+)*$")
VALUE = re.compile(rf"[^,()]*?([\w$]+)(?:\[[^\]]*\])*$|[^,()]*\(\*(?:const )?([\w$]+)(?:\[[^\]]*\])*\){GIVEN}$")
NESTED = re.compile(r"\{[^{}]*\}")
ONE_AFTER_ANOTHER = re.compile(r"[;}] static ")
PASTED = re.compile(r"([\w$]*?)##\w+(?:##([\w$]*))?")
COMPARED = re.compile(r"[!=]= &?([\w$]+)(?![\w$\[(])|(?<![\w$])([\w$]+) [!=]= ")
KEPT_WHOLE = re.compile(r"[{;\n] *static |noinline|constructor")
RUNS_UNCALLED = re.compile(r"(?!static )[^\n]*(?:constructor|\b(?:main|PyInit_\w+)\()")
PLAIN_VALUE = re.compile(r"static (?!.*\bvolatile )[^{}\[\]]*;$")
CHANGED = re.compile(r"&([\w$]+)|(?:\+\+|--)([\w$]+)|([\w$]+)(?:\+\+|--|\.| (?:[-+*/|&^%]|<<|>>)?=(?!=))")
MACRO_USE = re.compile(r"(?<![\w$])(?:Py_)?[A-Z][A-Z0-9_]+(\([^;\n]*)")
SMALL, SMALL_WRITTEN = 4000, 500
LARGE, MOST = 100_000, 4
HIDDEN = '__attribute__((visibility("hidden")))'
DATA, LIBRARY, PROGRAM = "data", "library", "program"


@dataclass
class Part:
    text: str
    kind: str = ""
    name: str = ""

    @cached_property
    def words(self) -> frozenset[str]:
        return frozenset(WORD.findall(QUOTED.sub("", self.text)))

    @cached_property
    def heading(self) -> frozenset[str]:
        return frozenset(WORD.findall(QUOTED.sub("", self.declared)))

    def copied(self, most: int) -> bool:
        if self.kind == "function":
            private = "static " in self.text.partition("\n")[0]
            return private and len(self.text) <= most and KEPT_WHOLE.search(self.text) is None
        return self.kind != "value" and (self.kind != "constant" or len(self.text) <= most)

    @property
    def shared(self) -> str:
        return STATIC.sub("", self.text, count=1)

    @property
    def declared(self) -> str:
        if self.kind == "function":
            return f"{HIDDEN} {self.shared[: self.shared.index('{')].rstrip()};"
        unset = ASSIGNED.split(self.shared, maxsplit=1)[0].rstrip(";")
        return f"extern {HIDDEN} {unset};"


def balance(line: str) -> int:
    plain = APOSTROPHE.sub("", QUOTED.sub("", line)) if '"' in line or "'" in line else line
    return plain.count("{") - plain.count("}")


def chunks(code: str) -> Iterator[str]:
    held: list[str] = []
    depth, directive = 0, False
    for line in code.split("\n"):
        if not held and not line.strip():
            continue
        starts = directive or line.startswith("#")
        directive = starts and line.endswith("\\")
        held.append(line)
        depth += 0 if starts else balance(line)
        alone = len(held) == 1 and MACRO_CALL.match(line)
        if depth == 0 and not directive and (alone or line.endswith((";", "}")) or (starts and held[0][:1] == "#")):
            yield "\n".join(held)
            held = []
    if held:
        raise InternalError(f"the C ends inside a definition: {held[0]}")


def several(text: str) -> InternalError:
    return InternalError(f"the C defines more than one thing at once: {text[:200]}")


def check_alone(text: str) -> None:
    outside = QUOTED.sub("", text)
    while (inner := NESTED.sub(";", outside)) != outside:
        outside = inner
    if ONE_AFTER_ANOTHER.search(outside):
        raise several(text)


def part_of(text: str) -> Part:
    text = text.lstrip()
    if text[0] != "#" and ONE_AFTER_ANOTHER.search(text):
        check_alone(text)
    bare = ATTRIBUTE.sub("", text, count=1) if text.startswith("__attribute__") else text
    if found := STRUCT.match(text):
        return Part(text, "type", found[1])
    if not bare.startswith(("static ", "int main(", "PyMODINIT_FUNC ")):
        return Part(text)
    record = RECORD.match(bare)
    start = record.end() if record else 0
    if found := FUNCTION.match(bare[: bare.index("{")].rstrip() if "{" in bare else bare[:-1]):
        return Part(text, "function" if "{" in text else "prototype", found[1])
    declared = ASSIGNED.split(bare[start:], maxsplit=1)[0].removesuffix(";")
    found = VALUE.match(declared)
    if found is None:
        raise several(text)
    before = declared[: found.start(found.lastindex or 0)]
    constant = before.endswith("const ") or (bare.startswith("static const ") and "*" not in before)
    return Part(text, "constant" if constant else "value", found[1] or found[2])


def parts_of(code: str) -> list[Part]:
    return [part_of(text) for text in chunks(code)]


def closure(start: Iterable[str], after: dict[str, set[str]]) -> set[str]:
    found = set(start)
    waiting = list(found)
    while waiting:
        fresh = after.get(waiting.pop(), set()) - found
        found |= fresh
        waiting += fresh
    return found


def read_by_all(parts: list[Part], named: Collection[str]) -> set[str]:
    loose = [part for part in parts if not part.name]
    words = {word for part in loose for word in part.words}
    ends = {found for part in loose for found in PASTED.findall(part.text)}
    return (words | {f"{first}{word}{last}" for first, last in ends for word in words}) & set(named)


def reached_parts(parts: list[Part]) -> list[Part]:
    after = defaultdict[str, set[str]](set)
    for part in parts:
        after[part.name] |= part.words
    first = [part.name for part in parts if part.kind == "function" and RUNS_UNCALLED.match(part.text)]
    found = closure([*read_by_all(parts, after), *first], after)
    return [part for part in parts if not part.name or part.name in found]


def fixed(part: Part, changed: Collection[str]) -> Part:
    if part.kind != "value" or part.name in changed or PLAIN_VALUE.match(part.text) is None:
        return part
    constant = re.sub(rf"(?<![\w$]){re.escape(part.name)}(?![\w$])", f"const {part.name}", part.text, count=1)
    return Part(constant, "constant", part.name)


def with_constants(parts: list[Part]) -> list[Part]:
    texts = [part.text for part in parts if part.kind in ("", "function")]
    changed = {name for text in texts for found in CHANGED.findall(text) for name in found}
    changed |= {word for text in texts for given in MACRO_USE.findall(text) for word in WORD.findall(given)}
    return [fixed(part, changed) for part in parts]


class Units:
    def __init__(self, parts: list[Part], written: Collection[str], changing: Collection[str]) -> None:
        self.parts = parts
        self.changing = changing
        self.named = {part.name for part in parts if part.name}
        self.loose = read_by_all(parts, self.named)
        users = defaultdict[str, set[str]](set)
        for part in parts:
            for word in part.words & self.named if part.name else ():
                users[word].add(part.name)
        self.homes = self.placed(closure(written, users))
        self.exported = self.used_elsewhere()

    def placed(self, own: set[str]) -> dict[str, str]:
        compared = {name for part in self.parts for found in COMPARED.findall(part.text) for name in found}
        apart = [
            part
            for part in self.parts
            if part.name in self.changing
            or not part.copied(SMALL_WRITTEN if part.name in own else SMALL)
            or (part.name in compared and part.kind in ("function", "constant"))
        ]
        homes: dict[str, str] = {}
        for unit in (LIBRARY, PROGRAM):
            held = [part for part in apart if (part.name in own) == (unit == PROGRAM)]
            count = min(MOST, sum(len(part.text) for part in held) // LARGE + 1)
            homes |= {part.name: f"{unit}{crc32(part.name.encode()) % count}" for part in held}
        return homes | dict.fromkeys(self.changing, DATA)

    def used_elsewhere(self) -> set[str]:
        found = self.loose & self.homes.keys()
        for part in self.parts:
            if part.name and part.kind != "prototype":
                home = self.homes.get(part.name)
                found |= {w for w in part.words & self.homes.keys() if w != part.name and self.homes[w] != home}
        return found

    def reached(self, unit: str) -> set[str]:
        after = defaultdict[str, set[str]](set)
        for part in self.parts:
            if part.name:
                here = self.homes.get(part.name, unit) == unit
                after[part.name] |= (part.words if here else part.heading) & self.named
        return closure([*self.loose, *(name for name, home in self.homes.items() if home == unit)], after)

    def written_in(self, part: Part, unit: str) -> str:
        home = self.homes.get(part.name)
        if home is None or (home == unit and part.name not in self.exported):
            return part.text
        if part.name not in self.exported:
            return ""
        if part.kind == "prototype":
            return f"{HIDDEN} {part.shared}"
        return part.shared if home == unit else part.declared

    def text(self, unit: str) -> str:
        reached = self.reached(unit)
        return "\n".join(self.written_in(p, unit) for p in self.parts if not p.name or p.name in reached) + "\n"


def units_of(program: CProgram) -> dict[str, str]:
    units = Units(with_constants(reached_parts(parts_of(program.text))), program.written, program.changing)
    return {name: units.text(name) for name in sorted(set(units.homes.values()))}
