import ast
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

from typethon import driver
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import FILE_START, UsageError, error_in, help_only
from typethon.diagnostics.load_order import SCRIPT
from typethon.libraries.registry import LIBRARIES
from typethon.manifest import (
    SETTINGS,
    Module,
    bundle_name,
    bundles,
    files_read,
    found,
    listed_paths,
    modules_near,
    settings,
)
from typethon.resolve.loads import read
from typethon.resolve.project import Origin, script
from typethon.validate.entry_guard import is_main_guard

SKIPPED = {"__pycache__", "node_modules", "site-packages"}
LOADED = '\n\ndef main() -> None:\n    pass\n\n\nif __name__ == "__main__":\n    main()\n'


def text_in(path: Path) -> str:
    try:
        return read(path)
    except UnicodeDecodeError as e:
        message = f"the file is not UTF-8: it has the byte 0x{e.object[e.start]:02x} at position {e.start}"
        raise error_in(FILE_START, Code.INVALID_SYNTAX, message, fix=help_only("save it as UTF-8")) from None


@dataclass(frozen=True)
class Target:
    path: Path
    shown: str
    check: Callable[[str], object]
    given: str | None = None

    def source(self) -> str:
        return text_in(self.path) if self.given is None else self.given


def file_target(path: Path, module: bool = False) -> Target:
    check = driver.check_module if module else driver.check
    return Target(path, str(path), partial(check, origin=script(path)))


def group_origin(group: list[Module], packed: bool) -> Origin:
    first = group[0]
    root = first.top.parent
    prefix = Path(os.path.relpath(root))
    if len(group) == 1:
        return Origin(first.path, root, first.name, first.listed, prefix, packed, (first.name,))
    name = bundle_name(group)
    return Origin(root / name, root, name, name, prefix, packed, tuple(m.name for m in group))


def listed_target(group: list[Module]) -> Target:
    shown = os.path.relpath(group[0].path)
    origin = group_origin(group, packed=True)
    if len(group) == 1:
        return Target(group[0].path, shown, partial(driver.check_module, origin=replace(origin, label=shown)))
    return Target(group[0].path, origin.name, lambda _: driver.bundle_code(origin.name, origin), given="")


def loaded_target(path: Path) -> Target:
    origin = script(path)
    if not path.stem.isidentifier():
        return file_target(path)
    key = path.stem if origin.name == SCRIPT else origin.name
    entry = Origin(origin.root / f"{path.stem} alone", origin.root, prefix=Path(os.path.relpath(origin.root)))
    return Target(path, str(path), partial(driver.check, origin=entry), given=f"import {key}\n{LOADED}")


def lists_modules(folder: Path) -> bool:
    return (folder / SETTINGS).is_file() and bool(listed_paths(settings(folder)))


def skipped(folder: Path) -> bool:
    return folder.name in SKIPPED or folder.name.startswith(".") or (folder / "pyvenv.cfg").is_file()


def python_files(folder: Path) -> tuple[list[Path], list[Path]]:
    if lists_modules(folder):
        return [], [folder]
    files, projects = [], []
    for path in sorted(folder.iterdir()):
        if path.is_dir() and not skipped(path):
            inner, listing = python_files(path)
            files += inner
            projects += listing
        elif path.suffix == ".py" and path.name != "__init__.py":
            files.append(path)
    return files, projects


def runs(path: Path) -> bool:
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError):
        return True
    return any(map(is_main_guard, tree.body)) or LIBRARIES.serves(tree)


def loose_targets(files: list[Path], module: bool) -> list[Target]:
    near = {path: Path(os.path.relpath(path)) for path in files}
    if module:
        return [file_target(shown, module=True) for shown in near.values()]
    read = {path: files_read(found(path.parent, path.name)) for path in files}
    programs = [path for path in files if runs(path)]
    covered = {p for path in programs for p in read[path]}
    rest = [path for path in files if path not in covered]
    used = {p for path in rest for p in read[path] - {path}}
    made = [file_target(near[path]) for path in programs]
    for path in sorted(rest, key=lambda path: path in used):
        if path not in covered:
            covered |= read[path]
            made.append(loaded_target(near[path]))
    return made


def listed_targets(modules: Iterable[Module], within: Path) -> list[Target]:
    groups = bundles(modules)
    return [listed_target(group) for group in groups if any(m.path.is_relative_to(within) for m in group)]


def folder_targets(given: Path, module: bool) -> list[Target]:
    folder = given.resolve()
    near = modules_near(folder)
    files, projects = ([], []) if near else python_files(folder)
    made = listed_targets(near.values(), folder)
    made += [target for project in projects for target in listed_targets(modules_near(project).values(), project)]
    made += loose_targets(files, module)
    if not made:
        what = "module of `[tool.typethon] modules`" if near else "`.py` file"
        raise UsageError(f"there is no {what} in '{given}' to check")
    return made
