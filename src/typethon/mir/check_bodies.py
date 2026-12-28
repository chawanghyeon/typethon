from typethon.diagnostics.errors import CompileError, Diagnostic, Diagnostics, Span
from typethon.middle.program import Program
from typethon.middle.types import Fields
from typethon.mir.body import BasicBlock, Body, Local, lasting
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.changing import Changing
from typethon.mir.late_reads import LateReads
from typethon.mir.lending import Roots
from typethon.mir.load_order import LoadOrder
from typethon.mir.loans import held_by_names
from typethon.mir.module_changes import ModuleChanges
from typethon.mir.pointers import Handing, Handover, Pointing, change_globals, rebind_params
from typethon.mir.sharing import SharedValues
from typethon.mir.stoppers import stoppers_named
from typethon.mir.summaries import Summaries
from typethon.mir.unassigned import none_first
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
        self.outlived: set[Local] = set()
        self.roots: dict[str, Roots] = {}
        self.values = self.formed()

    def formed(self) -> SharedValues:
        self.body.blocks[:] = [BasicBlock(b.statements, b.terminator) for b in self.blocks]
        self.body.locals[:] = self.decls
        if self.pointing:
            Pointing(self.body, self.fields, self.pointing).run()
            change_globals(self.body)
        Handover(self.body).run()
        held = self.outlived | held_by_names(self.body)
        if held:
            lasting(self.body.blocks, held)
        if self.roots:
            Changing(self.body, self.roots).run()
        return SharedValues(self.body)

    def lend(self, roots: dict[str, Roots]) -> bool:
        self.roots = roots
        changed = bool(roots) and Changing(self.body, roots).run()
        self.values = self.formed() if changed else self.values
        return changed

    def settle(self, checker: BorrowChecker) -> bool:
        if checker.copied:
            self.values.copy(checker.copied)
            return True
        if checker.outlived is not None:
            self.outlived.add(checker.outlived)
            self.values = self.formed()
            return True
        wanted = self.handing.named([] if checker.refused is None else [checker.refused])
        wanted |= {taker for source in checker.used_after for taker in self.handing.takers(source)}
        owners = checker.moved_out & self.pointing
        if owners or wanted <= self.pointing | self.owning:
            swapped = self.handing.exchanged(self.pointing) - self.pointing - self.owning
            if not owners and not swapped:
                return False
            wanted, owners = (swapped, set()) if swapped else (wanted, self.handing.exchanged(owners))
        self.owning |= owners
        self.pointing = (self.pointing | wanted) - self.owning
        self.values = self.formed()
        return True


class BodyChecker:
    def __init__(self, form: BodyForm, summaries: Summaries) -> None:
        self.form = form
        self.summaries = summaries
        self.checker = self.started()

    def started(self) -> BorrowChecker:
        return BorrowChecker(self.form.body, self.form.fields, self.summaries)

    def run(self) -> None:
        while not self.settled():
            self.summaries.renew(self.form.body)
            self.checker = self.started()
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
    LateReads(checker.body, checker.summaries.prog, checker.after).check()


def problems(body: Body, fields: Fields, summaries: Summaries) -> list[Diagnostic]:
    errors = Diagnostics()
    checker = BorrowChecker(body, fields, summaries)
    with errors.within():
        checker.run()
        check_variants(checker)
    if checker.outlived is None:
        return errors.found
    lasting(body.blocks, {checker.outlived})
    return problems(body, fields, summaries)


def check_borrows(bodies: list[Body], prog: Program, errors: Diagnostics) -> Summaries:
    forms = [BodyForm(body, prog.fields()) for body in bodies]
    summaries, settled = Summaries(prog, bodies), False
    while not settled:
        if any([form.lend(summaries.roots) for form in forms]):
            summaries = Summaries(prog, bodies)
        chosen, mark = [form.pointing for form in forms], errors.mark()
        check_forms(forms, summaries, prog, errors)
        after = summaries if chosen == [form.pointing for form in forms] else Summaries(prog, bodies)
        settled = after is summaries or after.facts() == summaries.facts()
        if not settled:
            errors.undo(mark)
        summaries = after
    LoadOrder(summaries, errors).check()
    ModuleChanges(prog, errors).check(bodies, summaries)
    return summaries


def check_forms(forms: list[BodyForm], summaries: Summaries, prog: Program, errors: Diagnostics) -> None:
    fields, notes, failed = prog.fields(), prog.notes(), set[Span]()
    unchecked = prog.generic.funcs.keys() - prog.generic.written
    for form in sorted(forms, key=lambda form: form.body.name not in prog.generic.written):
        body, mark = form.body, errors.mark()
        if body.name in unchecked or body.span in failed:
            continue
        checker = BodyChecker(form, summaries)
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, summaries))
        with errors.within(None, notes.get(body.name)), none_first(body, prog, errors), ending:
            checker.run()
        if body.name in prog.generic.written and errors.mark() != mark:
            failed.add(body.span)
