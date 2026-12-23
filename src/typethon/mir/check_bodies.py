from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import CompileError, Diagnostic, Diagnostics
from typethon.middle.modes import Wanted
from typethon.middle.program import Program, RefMode
from typethon.middle.types import Fields
from typethon.mir.body import BasicBlock, Body, Local
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.effects import Effects
from typethon.mir.pointers import Handing, Handover, Pointing, change_globals, rebind_params
from typethon.mir.sharing import SharedValues
from typethon.mir.stoppers import stoppers_named
from typethon.mir.variants import VariantChecker


class BodyForm:
    def __init__(self, body: Body, fields: Fields, executable: bool) -> None:
        self.body, self.fields, self.executable = body, fields, executable
        rebind_params(body)
        self.blocks = [BasicBlock(b.statements, b.terminator) for b in body.blocks]
        self.decls = list(body.locals)
        self.handing = Handing(body, fields)
        self.pointing = self.handing.from_places()
        self.owning: set[Local] = set()
        self.values = self.formed()

    def formed(self) -> SharedValues:
        self.body.blocks[:] = [BasicBlock(b.statements, b.terminator) for b in self.blocks]
        self.body.locals[:] = self.decls
        if self.pointing:
            Pointing(self.body, self.fields, self.pointing).run()
            if self.executable:
                change_globals(self.body)
        Handover(self.body).run()
        return SharedValues(self.body)

    def settle(self, checker: BorrowChecker) -> bool:
        if checker.copied:
            self.values.copy(checker.copied)
            return True
        wanted = self.handing.named([] if checker.refused is None else [checker.refused])
        wanted |= {taker for source in checker.used_after for taker in self.handing.takers(source)}
        owners = checker.moved_out & self.pointing
        if not owners and wanted <= self.pointing | self.owning:
            return False
        self.owning |= owners
        self.pointing = (self.pointing | wanted) - self.owning
        self.values = self.formed()
        return True


class BodyChecker:
    def __init__(self, form: BodyForm, start: Callable[[], BorrowChecker]) -> None:
        self.form = form
        self.start = start
        self.checker = start()
        self.finished = False

    def run(self) -> None:
        while not self.settled():
            self.checker = self.start()
        check_variants(self.checker)
        self.finished = True

    def settled(self) -> bool:
        try:
            self.checker.run()
        except CompileError:
            if not self.form.settle(self.checker):
                raise
            return False
        return not self.checker.copied or not self.form.settle(self.checker)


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
    forms = [BodyForm(body, prog.fields(), prog.executable) for body in bodies]
    while True:
        pointing = [form.pointing for form in forms]
        mark = errors.mark()
        wanted = checked_once(forms, prog, errors)
        if pointing == [form.pointing for form in forms]:
            return wanted
        errors.undo(mark)


def checked_once(forms: list[BodyForm], prog: Program, errors: Diagnostics) -> Wanted:
    fields, notes, effects = prog.fields(), prog.notes(), Effects(prog, [form.body for form in forms])
    wanted = Wanted()
    for form in forms:
        body = form.body
        checker = BodyChecker(form, partial(BorrowChecker, body, fields, effects))
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, effects))
        with errors.within(None, notes.get(body.name)), ending:
            checker.run()
        if not checker.finished and prog.funcs[body.name].lends is not RefMode.NEVER:
            wanted.failed.add(body.name)
        wanted.add(checker.checker.wanted)
    return wanted
