from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import CompileError, Diagnostic, Diagnostics
from typethon.middle.program import Program
from typethon.middle.types import Fields
from typethon.mir.body import BasicBlock, Body, Local
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.changing import Changing
from typethon.mir.lending import Roots
from typethon.mir.module_changes import ModuleChanges
from typethon.mir.pointers import Handing, Handover, Pointing, change_globals, rebind_params
from typethon.mir.sharing import SharedValues
from typethon.mir.stoppers import stoppers_named
from typethon.mir.summaries import Summaries
from typethon.mir.variants import VariantChecker


class BodyForm:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body, self.fields = body, fields
        rebind_params(body)
        self.blocks = [BasicBlock(b.statements, b.terminator) for b in body.blocks]
        self.decls = list(body.locals)
        self.handing = Handing(body, fields)
        self.pointing = self.handing.from_places()
        self.owning: set[Local] = set()
        self.changing: set[Local] = set()
        self.roots: dict[str, Roots] = {}
        self.values = self.formed()

    def formed(self) -> SharedValues:
        self.body.blocks[:] = [BasicBlock(b.statements, b.terminator) for b in self.blocks]
        self.body.locals[:] = self.decls
        if self.pointing:
            Pointing(self.body, self.fields, self.pointing).run()
            change_globals(self.body)
        Handover(self.body).run()
        if self.roots:
            Changing(self.body, self.roots).run(self.changing)
        return SharedValues(self.body)

    def lend(self, roots: dict[str, Roots]) -> bool:
        self.roots = roots
        changed = bool(roots) and Changing(self.body, roots).run(self.changing)
        self.values = self.formed() if changed else self.values
        return changed

    def settle(self, checker: BorrowChecker) -> bool:
        if not checker.changing <= self.changing:
            self.changing |= checker.changing
            self.values = self.formed()
            return True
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

    def run(self) -> None:
        while not self.settled():
            self.checker = self.start()
        check_variants(self.checker)

    def settled(self) -> bool:
        try:
            self.checker.run()
        except CompileError:
            if not self.form.settle(self.checker):
                raise
            return False
        return not self.checker.copied or not self.form.settle(self.checker)


def check_variants(checker: BorrowChecker) -> None:
    VariantChecker(checker.body, checker.summaries, checker.shared).run()


def problems(body: Body, fields: Fields, summaries: Summaries) -> list[Diagnostic]:
    errors = Diagnostics()
    with errors.within():
        checker = BorrowChecker(body, fields, summaries)
        checker.run()
        check_variants(checker)
    return errors.found


def check_borrows(bodies: list[Body], prog: Program, errors: Diagnostics) -> None:
    forms = [BodyForm(body, prog.fields()) for body in bodies]
    while True:
        chosen = [(form.pointing, frozenset(form.changing)) for form in forms]
        mark = errors.mark()
        summaries = checked_once(forms, prog, errors)
        if chosen == [(form.pointing, frozenset(form.changing)) for form in forms]:
            ModuleChanges(prog, errors).check(bodies, summaries)
            return
        errors.undo(mark)


def checked_once(forms: list[BodyForm], prog: Program, errors: Diagnostics) -> Summaries:
    fields, notes, summaries = prog.fields(), prog.notes(), Summaries(prog, [form.body for form in forms])
    if any([form.lend(summaries.roots) for form in forms]):
        summaries = Summaries(prog, [form.body for form in forms])
    for form in forms:
        body = form.body
        checker = BodyChecker(form, partial(BorrowChecker, body, fields, summaries))
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, summaries))
        with errors.within(None, notes.get(body.name)), ending:
            checker.run()
    return summaries
