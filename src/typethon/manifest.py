import ast
import functools
import hashlib
import os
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


def imported_keys(path: Path, root: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return set()
    package = path.relative_to(root).parent.parts
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            keys.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            above = package[: len(package) - node.level + 1] if node.level else ()
            keys.update(".".join(filter(None, (*above, node.module, alias.name))) for alias in node.names)
    return keys


def files_of(key: str, root: Path) -> set[Path]:
    parts = key.split(".")
    stems = [root.joinpath(*parts[:k]) for k in range(1, len(parts) + 1)]
    return {p for stem in stems for p in (stem / "__init__.py", stem.parent / f"{stem.name}.py") if p.is_file()}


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


def contents(paths: Iterable[Path], root: Path) -> list[tuple[str, str]]:
    return sorted((p.relative_to(root).as_posix(), hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths)


@functools.cache
def compiler_contents() -> list[tuple[str, str]]:
    return contents((p for p in PACKAGE.rglob("*") if p.suffix in (".py", ".h")), PACKAGE)


def c_compiler() -> list[str]:
    return shlex.split(os.environ.get("CC") or sysconfig.get_config_var("CC") or "cc")


def build_key(m: Module) -> str:
    command = c_compiler()
    target = (sys.version, EXTENSION, sysconfig.get_platform(), sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET"))
    tools = (command, shutil.which(command[0]), os.environ.get("CFLAGS"))
    files, root = files_read(m), m.top.parent
    parts = (m.name, contents(files, root), packages_seen(files, root), compiler_contents(), target, tools)
    return hashlib.sha256(repr(parts).encode()).hexdigest()
