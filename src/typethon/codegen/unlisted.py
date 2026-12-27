import ast
from collections.abc import Iterator

from typethon.codegen.exports import Crossing
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.bundle import unlisted_help
from typethon.middle.function_names import starts
from typethon.middle.program import Program
from typethon.mir.body import Body
from typethon.mir.summaries import Summaries

CLASS = "this class would be two classes: Python has one from this file, and the compiled module another"
OBJECT = "this object would be two objects: Python has one from this file, and the compiled module makes another"
VALUE = "this value would be two values: Python has one from this file, and the compiled module changes another"


def written_apart(prog: Program, bodies: list[Body], crossing: Crossing) -> Iterator[tuple[str, str]]:
    records = [name for name, (t, _) in prog.records.items() if t in crossing.types or name in (prog.exports or ())]
    for name in [*prog.exceptions, *(t.name for t in crossing.classes), *records]:
        yield name, CLASS
    for name in prog.held_by_python:
        yield name, OBJECT
    if any(map(starts, prog.funcs)):
        for name in sorted(changed_apart(prog, bodies)):
            yield name, VALUE


def built_at(prog: Program) -> dict[str, ast.stmt]:
    begun = [node for name, func in prog.funcs.items() if starts(name) for node in func.node.body]
    return {name: node for node in reversed(begun) for name in prog.bindings.targets(node)} | prog.bundle.nodes


def changed_apart(prog: Program, bodies: list[Body]) -> set[str]:
    summaries, built = Summaries(prog, bodies), built_at(prog)
    tags = {name: vars(node).get("file") for name, node in built.items()}
    begun = [change for body in bodies if starts(body.name) for change in summaries.changed_from(body)]
    elsewhere = {name for name, file in begun if None not in (file, tags.get(name)) and file != tags[name]}
    return summaries.changed | prog.bundle.changed | elsewhere


def check_unlisted(prog: Program, bodies: list[Body], crossing: Crossing, errors: Diagnostics) -> None:
    bundle, told, built = prog.bundle, set[str](), built_at(prog)
    if not bundle.strict or all(file.listed for file in bundle.files.values()):
        return
    for name, reason in written_apart(prog, bodies, crossing):
        node = prog.classes[name].node if name in prog.classes else built.get(name)
        home = bundle.files.get("" if node is None else bundle.tagged(node))
        if node is not None and home is not None and not home.listed and home.name not in told:
            told.add(home.name)
            errors.record(
                error_at(node, Code.INVALID_IMPORT, reason, help_only(unlisted_help(home.label, home.installed)))
            )
