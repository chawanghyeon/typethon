import ast
import functools
import hashlib
import os
import re
import shlex
import shutil
import sys
import sysconfig
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.machinery import PathFinder
from importlib.util import find_spec
from pathlib import Path

from typethon.shipped import shipped_with

SETTINGS = "pyproject.toml"
PACKAGE = Path(__file__).parent
EXTENSION = sysconfig.get_config_var("EXT_SUFFIX")


@dataclass(frozen=True)
class Module:
    path: Path
    name: str
    top: Path
    listed: str


def settings(root: Path) -> dict:
    return tomllib.loads((root / SETTINGS).read_text(encoding="utf-8"))


def listed_paths(config: dict) -> list[str]:
    return config.get("tool", {}).get("typethon", {}).get("modules", [])


def found(root: Path, relative: str) -> Module:
    path = root / relative
    if path.suffix != ".py" or not path.is_file():
        raise ValueError(f"`{relative}` in `[tool.typethon] modules` is not a Python file in the project")
    if path.name == "__init__.py":
        raise ValueError(f"`{relative}` in `[tool.typethon] modules` is left to Python: list the files it imports")
    top = path
    while (top.parent / "__init__.py").exists():
        top = top.parent
    dotted = path.relative_to(top.parent).with_suffix("")
    return Module(path, ".".join(dotted.parts), top, relative)


@functools.cache
def modules_near(folder: Path) -> dict[Path, Module]:
    root = next((place for place in (folder, *folder.parents) if (place / SETTINGS).is_file()), None)
    if root is None:
        return {}
    paths = {(root / relative).resolve(): relative for relative in listed_paths(settings(root))}
    return {path: found(root, relative) for path, relative in paths.items() if path.is_file()}


def imported_keys(path: Path, root: Path) -> frozenset[str]:
    seen = path.stat()
    return keys_in(path, root, (seen.st_mtime_ns, seen.st_size))


@functools.cache
def keys_in(path: Path, root: Path, state: tuple[int, int]) -> frozenset[str]:
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return frozenset()
    package = path.relative_to(root).parent.parts
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            keys.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            above = package[: len(package) - node.level + 1] if node.level else ()
            keys.update(".".join(filter(None, (*above, node.module, alias.name))) for alias in node.names)
    return frozenset(keys)


def files_of(key: str, root: Path) -> set[Path]:
    parts = key.split(".")
    stems = [root.joinpath(*parts[:k]) for k in range(1, len(parts) + 1)]
    return {p for stem in stems for p in (stem / "__init__.py", stem.parent / f"{stem.name}.py") if p.is_file()}


def bundles(modules: Iterable[Module]) -> list[list[Module]]:
    listed = list(modules)
    read = {m: files_read(m) for m in listed}
    found: list[list[Module]] = []
    for m in listed:
        near = [other for other in listed if other.top.parent == m.top.parent]
        linked = {m, *(other for other in near if other.path in read[m] or m.path in read[other])}
        joined = [group for group in found if not linked.isdisjoint(group)]
        found = [group for group in found if group not in joined]
        found.append([*(other for group in joined for other in group), m])
    return [sorted(group, key=listed.index) for group in found]


def bundle_with(m: Module) -> list[Module]:
    return next(group for group in bundles(modules_near(m.path.parent).values()) if m in group)


def bundle_name(group: list[Module]) -> str:
    return f"{group[0].name.replace('_', '_1').replace('.', '_')}__typethon"


def files_read(m: Module) -> set[Path]:
    root = m.top.parent
    reached = {m.path, *files_of(m.name, root)}
    waiting = [*reached]
    while waiting:
        fresh = {p for key in imported_keys(waiting.pop(), root) for p in files_of(key, root)} - reached
        reached |= fresh
        waiting += fresh
    return reached


def installed(module: str) -> bool:
    top, *inner = module.split(".")
    try:
        found = find_spec(top)
    except (ImportError, ValueError):
        return False
    path = top
    for name in inner:
        if found is None or found.submodule_search_locations is None:
            break
        path = f"{path}.{name}"
        found = PathFinder.find_spec(path, list(found.submodule_search_locations))
    return found is not None


def packages_seen(paths: Iterable[Path], root: Path) -> list[tuple[str, bool]]:
    keys = {key for path in paths for key in imported_keys(path, root) if not files_of(key, root)}
    return sorted((key, installed(key)) for key in keys if key.partition(".")[0] not in sys.stdlib_module_names)


def shipped_contents(packages: list[tuple[str, bool]]) -> list[tuple[str, str]]:
    homes = filter(None, map(shipped_with, dict.fromkeys(key.partition(".")[0] for key, _ in packages)))
    return [read for home in homes for read in contents(home.files, home.root)]


def contents(paths: Iterable[Path], root: Path) -> list[tuple[str, str]]:
    return sorted((p.relative_to(root).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths)


@functools.cache
def compiler_contents() -> list[tuple[str, str]]:
    return contents((p for p in PACKAGE.rglob("*") if p.suffix in (".py", ".h")), PACKAGE)


def c_compiler() -> list[str]:
    if os.environ.get("CC"):
        return shlex.split(os.environ["CC"])
    given = shlex.split(sysconfig.get_config_var("CC") or "cc")
    if shutil.which(given[0]):
        return given
    return next(([name] for name in ("cc", "clang", "gcc") if shutil.which(name)), given)


MISSING = re.compile(
    r"library '(?:sqlite3|z)' not found|library not found for -l(?:sqlite3|z)\b|(?:cannot find|unable to find library) "
    r"-l(?:sqlite3|z)\b|'?\b(?:sqlite3|zlib)\.h'?(?: file not found|: No such file or directory)"
)


def missing_library(said: str) -> str | None:
    found = MISSING.search(said)
    return None if found is None else found[0]


def cache_folder(kind: str) -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "typethon" / kind


def build_key(group: list[Module]) -> str:
    command = c_compiler()
    target = (sys.version, EXTENSION, sysconfig.get_platform(), sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET"))
    tools = (command, shutil.which(command[0]), os.environ.get("CFLAGS"))
    files, root = set[Path]().union(*map(files_read, group)), group[0].top.parent
    names, read = [m.name for m in group], contents(files, root)
    packages = packages_seen(files, root)
    parts = (names, read, packages, shipped_contents(packages), compiler_contents(), target, tools)
    return hashlib.sha256(repr(parts).encode()).hexdigest()
