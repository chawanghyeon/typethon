from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import CompileError, Diagnostic, Diagnostics
from typethon.middle.modes import Wanted
from typethon.middle.program import Program, RefMode
from typethon.middle.types import Fields
from typethon.mir.body import Body
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.effects import Effects, handed_params
from typethon.mir.sharing import SharedValues
from typethon.mir.stoppers import stoppers_named
from typethon.mir.variants import VariantChecker


class BodyChecker:
    def __init__(self, values: SharedValues, start: Callable[[], BorrowChecker]) -> None:
        self.values = values
        self.start = start
        self.checker = start()
        self.finished = False

    def run(self) -> None:
        while not self.settled():
            self.values.copy(self.checker.copied)
            self.checker = self.start()
        check_variants(self.checker)
        self.finished = True

    def settled(self) -> bool:
        try:
            self.checker.run()
        except CompileError:
            if not self.checker.copied:
                raise
        return not self.checker.copied


def check_variants(checker: BorrowChecker) -> None:
    VariantChecker(checker.body, checker.effects, checker.shared).run()


def problems(body: Body, fields: Fields, effects: Effects) -> list[Diagnostic]:
    errors = Diagnostics()
    with errors.within():
        checker = BorrowChecker(body, fields, effects)
        checker.run()
        check_variants(checker)
    return errors.found


def check_borrows(bodies: list[Body], prog: Program, errors: Diagnostics) -> Wanted:
    shared = [SharedValues(body) for body in bodies]
    fields, notes, effects = prog.fields(), prog.notes(), Effects(prog, bodies)
    wanted = Wanted(handed=handed_params(bodies, prog))
    for body, values in zip(bodies, shared, strict=True):
        checker = BodyChecker(values, partial(BorrowChecker, body, fields, effects))
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, effects))
        with errors.within(None, notes.get(body.name)), ending:
            checker.run()
        if not checker.finished:
            wanted.broken.add(body.name)
        if not checker.finished and prog.funcs[body.name].lends is not RefMode.NEVER:
            wanted.failed.add(body.name)
        wanted.add(checker.checker.wanted)
    return wanted
