import ast
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from support.runtime_c import RUNTIME, WORD, defined_name, runtime_texts

from typethon.libraries.registry import LIBRARIES

SOURCE = RUNTIME.parent
CONTINUES = re.compile(r"[}\s#/]|\w+:$|$")
PASTED = re.compile(r"(tt_\w+)##")
HOLE = "\x00"
HOLES = re.compile(rf"(?:\{{\w+\}}|{HOLE})+")
TEMPLATE = re.compile(rf"(?:tt|TT)_\w*{HOLE}[\w{HOLE}]*")
NATIVE = re.compile(r"(?:native_|\{PREFIX\})(\w+)")
PLAIN = re.compile(r"[\w.$ ]+")
MANGLED = ("N_", "C_")
LOOSE = ""


@dataclass
class Written:
    words: set[str] = field(default_factory=set)
    natives: set[str] = field(default_factory=set)
    pieces: defaultdict[Path, set[str]] = field(default_factory=lambda: defaultdict(set))
    templates: set[tuple[str, Path]] = field(default_factory=set)

    def read(self, path: Path) -> None:
        source = path.read_text()
        self.natives.update(NATIVE.findall(source))
        for text in texts_in(ast.parse(source)):
            words = WORD.findall(text)
            self.words.update(words, (w.replace("tt_str_", "tt_bytes_") for w in words))
            self.templates.update((made, path.parent) for made in TEMPLATE.findall(HOLES.sub(HOLE, text)))
            if PLAIN.fullmatch(text):
                self.pieces[path.parent].update(piece for word in text.split() for piece in pieces_of(word))

    def allowed(self, template: str, folder: Path) -> set[str]:
        fixed = template.replace(HOLE, "").strip("tT_")
        if fixed and template.count(HOLE) == 1:
            return self.natives.union(*self.pieces.values())
        return self.natives | self.pieces[folder]

    @cached_property
    def patterns(self) -> list[tuple[re.Pattern[str], set[str]]]:
        return [(re.compile(made.replace(HOLE, r"(\w*)")), self.allowed(made, at)) for made, at in self.templates]

    def builds(self, name: str) -> bool:
        for pattern, allowed in self.patterns:
            filled = pattern.fullmatch(name)
            if filled and {unmangled(part) for part in filled.groups()} <= allowed:
                return True
        return False


def texts_in(tree: ast.Module) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            yield "".join(str(v.value) if isinstance(v, ast.Constant) else HOLE for v in node.values)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def unmangled(part: str) -> str:
    return (part[2:] if part.startswith(MANGLED) else part).lower()


def pieces_of(word: str) -> tuple[str, str]:
    piece = word.replace(".", "_").replace("$", "").lower()
    return piece, piece.removeprefix("is")


def runtime_definitions() -> tuple[dict[str, str], dict[str, list[str]]]:
    places: dict[str, str] = {}
    lines: dict[str, list[str]] = {LOOSE: []}
    for file, text in runtime_texts().items():
        owner = LOOSE
        for number, line in enumerate(text.split("\n"), 1):
            if name := defined_name(line):
                owner = name
                places.setdefault(owner, f"{file}:{number}")
            elif not CONTINUES.match(line):
                owner = LOOSE
            lines.setdefault(owner, []).append(line)
    return places, lines


def reached(places: dict[str, str], lines: dict[str, list[str]], written: Written) -> set[str]:
    kept: set[str] = set()
    pending = [LOOSE, *(name for name in places if name in written.words or written.builds(name))]
    while pending:
        name = pending.pop()
        if name in kept:
            continue
        kept.add(name)
        body = "\n".join(lines[name])
        pending += [word for word in WORD.findall(body) if word in places]
        pending += [other for prefix in PASTED.findall(body) for other in places if other.startswith(prefix)]
    return kept


def test_every_function_and_macro_of_the_runtime_is_used() -> None:
    written = Written()
    for path in SOURCE.rglob("*.py"):
        written.read(path)
    written.natives.update(name.lower() for library in LIBRARIES.known for name in library.class_rules)
    places, lines = runtime_definitions()
    kept = reached(places, lines, written)
    assert [f"{place} {name}" for name, place in places.items() if name not in kept] == []
