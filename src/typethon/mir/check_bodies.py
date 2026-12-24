from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import CompileError, Diagnostic, Diagnostics
from typethon.middle.contracts import lending_error
from typethon.middle.modes import Wanted
from typethon.middle.program import Program
from typethon.middle.types import Fields
from typethon.mir.body import BasicBlock, Body, Local
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.changing import Changing
from typethon.mir.effects import Effects, Roots
from typethon.mir.module_changes import ModuleChanges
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
        self.changing: set[Local] = set()
        self.roots: dict[str, Roots] = {}
        self.values = self.formed()

    def formed(self) -> SharedValues:
        self.body.blocks[:] = [BasicBlock(b.statements, b.terminator) for b in self.blocks]
        self.body.locals[:] = self.decls
        if self.pointing:
            Pointing(self.body, self.fields, self.pointing).run()
            if self.executable:
                change_globals(self.body)
        Handover(self.body).run()
        if self.roots:
            Changing(self.body, self.roots, self.executable).run(self.changing)
        return SharedValues(self.body)

    def lend(self, roots: dict[str, Roots]) -> bool:
        self.roots = roots
        changed = bool(roots) and Changing(self.body, roots, self.executable).run(self.changing)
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
        chosen = [(form.pointing, frozenset(form.changing)) for form in forms]
        mark = errors.mark()
        wanted = checked_once(forms, prog, errors)
        if chosen == [(form.pointing, frozenset(form.changing)) for form in forms]:
            changes = ModuleChanges(prog, errors)
            for body in bodies:
                changes.check(body)
            return wanted
        errors.undo(mark)


def unwritten_lending(prog: Program, body: Body, roots: Roots | None) -> CompileError | None:
    func = prog.funcs[body.name]
    learned = func.lends and not func.borrows and func.node.returns is not None
    if not learned or roots is None or not roots.params:
        return None
    return lending_error(func, body.locals[min(roots.params) + 1].text)


def checked_once(forms: list[BodyForm], prog: Program, errors: Diagnostics) -> Wanted:
    fields, notes, effects = prog.fields(), prog.notes(), Effects(prog, [form.body for form in forms])
    if any([form.lend(effects.roots) for form in forms]):
        effects = Effects(prog, [form.body for form in forms])
    wanted = Wanted()
    for form in forms:
        body = form.body
        checker = BodyChecker(form, partial(BorrowChecker, body, fields, effects))
        ending = stoppers_named(body, prog.silent, lambda cut: problems(cut, fields, effects))
        with errors.within(None, notes.get(body.name)), ending:
            checker.run()
            if (error := unwritten_lending(prog, body, effects.roots.get(body.name))) is not None:
                raise error
        wanted.add(checker.checker.wanted)
    return wanted
