import ast
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field, replace

Start = tuple[str, int]
LOADED: Start = ("", 0)


@dataclass(frozen=True)
class ModuleFile:
    name: str
    tag: int
    label: str
    listed: bool
    imports: tuple[tuple[int, str], ...] = ()
    exports: tuple[tuple[str, str], ...] = ()
    left: bool = False
    late: frozenset[str] = frozenset()
    doc: str | None = None
    installed: bool = False

    def segment(self, rank: int) -> int:
        return sum(at <= rank for at, _ in self.imports)


def unlisted_help(label: str, installed: bool) -> str:
    if installed:
        return "an installed package is compiled into this module: take and return a class of this file instead"
    listing = "list it in `[tool.typethon] modules`"
    if label.endswith("__init__.py"):
        return f"move this into a file of its own, and {listing}"
    return f"`{label}` is read by a listed module: {listing} too, so both share it"


def folders_above(name: str) -> list[str]:
    parts = name.split(".")
    return [".".join(parts[:k]) for k in range(1, len(parts))]


def reached(start: list[str], edges: Callable[[str], Iterable[str]]) -> list[str]:
    found, waiting = list[str](), list(start)
    while waiting:
        at = waiting.pop(0)
        if at not in found:
            found.append(at)
            waiting += edges(at)
    return found


@dataclass
class Bundle:
    files: dict[str, ModuleFile] = field(default_factory=dict)
    homes: dict[str, str] = field(default_factory=dict)
    nodes: dict[str, ast.stmt] = field(default_factory=dict)
    strict: bool = False
    changed: set[str] = field(default_factory=set)
    idle: frozenset[str] = frozenset()
    starts: dict[str, Start] = field(default_factory=dict)
    given: dict[str, set[str]] = field(default_factory=dict)

    @property
    def listed(self) -> list[ModuleFile]:
        return [file for file in self.files.values() if file.listed]

    @property
    def several(self) -> bool:
        return len(self.listed) > 1

    def offering(self, names: Collection[str]) -> "Bundle":
        def left(file: ModuleFile) -> ModuleFile:
            return replace(file, exports=tuple(pair for pair in file.exports if pair[1] in names))

        return replace(self, files={key: left(file) for key, file in self.files.items()})

    def tagged(self, node: ast.AST) -> str:
        tag = vars(node).get("file")
        return next((file.name for file in self.files.values() if file.tag == tag), "")

    def home(self, name: str, node: ast.AST | None = None) -> str:
        return self.homes.get(name) or ("" if node is None else self.tagged(node))

    def reached(self, start: list[str]) -> list[str]:
        return reached(start, lambda name: [key for _, key in self.files[name].imports])

    def loaded_with(self, name: str) -> list[str]:
        def at_once(name: str) -> list[str]:
            return [key for _, key in self.files[name].imports if key not in self.files[name].late]

        return reached([name], at_once)

    @property
    def cyclic(self) -> bool:
        return any(file.name in self.reached([key]) for file in self.files.values() for _, key in file.imports)
