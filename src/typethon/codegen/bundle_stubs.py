import ast
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace

from typethon.codegen.exports import Crossing, exported
from typethon.codegen.shelves import BundleShelf
from typethon.codegen.stub import shown_exceptions, stub_source
from typethon.diagnostics.errors import restore
from typethon.middle.bundle import ModuleFile
from typethon.middle.program import Program
from typethon.syntax.walk import walk


def known_things(prog: Program) -> list[str]:
    crossed = Crossing(prog, exported(prog))
    classes = [t.name for t in crossed.classes]
    records = [name for name, (t, _) in prog.records.items() if name in (prog.exports or ()) or t in crossed.types]
    return [*classes, *records, *shown_exceptions(prog)]


def reads(tree: ast.Module) -> list[str]:
    names = [n.id for n in walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
    return list(dict.fromkeys(names))


def line_for(prog: Program, home: str, name: str, local: str) -> str:
    return f"from {home} import {prog.renames.get(name, name)} as {local}"


def file_stub(shelf: BundleShelf, file: ModuleFile, things: list[str]) -> str:
    prog = shelf.prog
    held = {name: shelf.home(name) for name in things}
    held |= {name: shelf.holder(name) for name in [f.name for f in exported(prog)] + list(prog.constants)}
    own = [name for name, home in held.items() if home == file.name]
    constants = {name: given for name, given in prog.constants.items() if name in own}
    objects = {name: prog.bundle.home(name, node) for name, node in prog.held_by_python.items()}
    away = {name: home for name, home in (held | objects).items() if home != file.name}
    kept = {name: node for name, node in prog.held_by_python.items() if objects[name] == file.name}
    mine = replace(prog, exports=own, constants=constants, held_by_python=kept)
    text = stub_source(mine, frozenset(away), [x for x, _ in file.exports])
    handed = [(local, name) for local, name in file.exports if name in away]
    read = [name for name in reads(ast.parse(text)) if name in away]
    clear = clear_names(prog, [*own, *read])
    lines = [line_for(prog, away[name], name, local) for local, name in handed]
    lines += [
        line_for(prog, away[name], name, prog.renames.get(name, name) if name in clear else name) for name in read
    ]
    renames = {name: written for name, written in prog.renames.items() if name in clear or name not in read}
    made = restore(text, renames)
    gap = [] if made.startswith(("from ", "import ")) or not lines else ["", ""]
    return "\n".join([*sorted(set(lines)), *gap, made])


def clear_names(prog: Program, names: Iterable[str]) -> set[str]:
    counts = Counter(prog.renames.get(name, name) for name in names)
    return {name for name in names if counts[prog.renames.get(name, name)] == 1}


def bundle_stubs(prog: Program) -> dict[str, str]:
    shelf, things = BundleShelf(prog, ""), known_things(prog)
    return {file.name: file_stub(shelf, file, things) for file in prog.bundle.listed}
