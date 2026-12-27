from collections.abc import Iterator

from typethon.codegen.exports import Crossing
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.bundle import unlisted_help
from typethon.middle.program import Program, starts
from typethon.mir.body import Body
from typethon.mir.summaries import Summaries

CLASS = "this class would be two classes: Python has one from this file, and the compiled module another"
VALUE = "this value would be two values: Python has one from this file, and the compiled module changes another"


def written_apart(prog: Program, bodies: list[Body], crossing: Crossing) -> Iterator[tuple[str, str]]:
    records = [name for name, (t, _) in prog.records.items() if t in crossing.types or name in (prog.exports or ())]
    for name in [*prog.exceptions, *(t.name for t in crossing.classes), *records]:
        yield name, CLASS
    if any(map(starts, prog.funcs)):
        for name in sorted(Summaries(prog, bodies).changed):
            yield name, VALUE


def check_unlisted(prog: Program, bodies: list[Body], crossing: Crossing, errors: Diagnostics) -> None:
    bundle, told = prog.bundle, set[str]()
    if not bundle.strict or all(file.listed for file in bundle.files.values()):
        return
    for name, reason in written_apart(prog, bodies, crossing):
        node = prog.classes[name].node if name in prog.classes else bundle.nodes.get(name)
        home = bundle.files.get("" if node is None else bundle.tagged(node))
        if node is not None and home is not None and not home.listed and home.name not in told:
            told.add(home.name)
            errors.record(error_at(node, Code.INVALID_IMPORT, reason, help_only(unlisted_help(home.label))))
