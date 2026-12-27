import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, help_only, replaced
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.branches import removed, settled, without_condition
from typethon.syntax.expressions import IMPURE, is_not, named
from typethon.syntax.rebinding import end, is_written, start
from typethon.syntax.walk import parents_in, walk
from typethon.typeck.state import FnCtxt

LOOSE = (ast.BoolOp, ast.IfExp, ast.Lambda, ast.NamedExpr)


def quiet(e: ast.expr) -> bool:
    asks = ("isinstance", "type", "hasattr")
    return all(isinstance(n, ast.Call) and named(n.func, asks) for n in walk(e) if isinstance(n, IMPURE))


def gives_bool(e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return all(map(gives_bool, e.values))
    return isinstance(e, ast.Compare) or is_not(e) or (quiet(e) and isinstance(e, ast.Call))


def enclosed(e: ast.expr) -> str:
    text = source_text(e)
    return f"({text})" if isinstance(stands_for(e), LOOSE) else text


def joined_operands(whole: ast.BoolOp, kept: list[ast.expr]) -> str:
    word = " or " if isinstance(whole.op, ast.Or) else " and "
    bare = len(kept) == 1 and isinstance(stands_for(kept[0]), ast.BoolOp)
    return source_text(kept[0]) if bare else word.join(map(enclosed, kept))


def without_operand(whole: ast.BoolOp, e: ast.expr) -> Edit:
    return replaced(whole, joined_operands(whole, [v for v in whole.values if v is not e]))


def chosen_operands(whole: ast.BoolOp, e: ast.expr, answer: bool) -> Edit | None:
    at = next((i for i, v in enumerate(whole.values) if start(v) == start(e) and end(v) == end(e)), None)
    if at is None:
        return None
    ends = answer is isinstance(whole.op, ast.Or)
    kept = whole.values[: at + 1] if ends else [v for v in whole.values if v is not whole.values[at]]
    return replaced(whole, joined_operands(whole, kept)) if kept else None


class Answered:
    def __init__(self, function: ast.AST, source: str) -> None:
        self.parents, self.source = parents_in(function), source

    def edit(self, e: ast.expr, answer: bool) -> Edit:
        held = self.parents.get(e)
        made = held is None or type(stands_for(held)) is not type(held)
        found = None if held is None or made else self.within(held, e, answer)
        return replaced(e, str(answer)) if found is None else found

    def truth(self, e: ast.expr, answer: bool) -> Edit | None:
        held = self.parents.get(e)
        whole = None if held is None else stands_for(held)
        if held is None or whole is None:
            return None
        if whole is not held and isinstance(whole, ast.BoolOp):
            return chosen_operands(whole, e, answer)
        return self.edit(e, answer) if type(whole) is type(held) else None

    def within(self, held: ast.AST, e: ast.expr, answer: bool) -> Edit | None:
        if isinstance(held, ast.expr) and is_not(held):
            return self.edit(held, not answer)
        if isinstance(held, ast.BoolOp):
            return self.operand(held, e, answer)
        if isinstance(held, ast.comprehension):
            return without_condition(self.source, held, e) if answer and e in held.ifs else None
        return self.branch(held, answer) if getattr(held, "test", None) is e else None

    def branch(self, held: ast.AST, answer: bool) -> Edit | None:
        if isinstance(held, ast.IfExp):
            return replaced(held, enclosed(held.body if answer else held.orelse))
        if isinstance(held, ast.Assert) and answer:
            return removed(self.source, held)
        return settled(self.source, held, answer) if isinstance(held, ast.If) else None

    def only_tested(self, e: ast.expr) -> bool:
        held = self.parents.get(e)
        if isinstance(held, ast.BoolOp):
            return self.only_tested(held)
        if isinstance(held, ast.comprehension):
            return e in held.ifs
        return getattr(held, "test", None) is e or (held is not None and is_not(held))

    def operand(self, whole: ast.BoolOp, e: ast.expr, answer: bool) -> Edit | None:
        before = whole.values[: whole.values.index(e)]
        exact = all(map(gives_bool, before)) or self.only_tested(whole)
        if answer is isinstance(whole.op, ast.And):
            return without_operand(whole, e) if exact or e is not whole.values[-1] else None
        return self.edit(whole, answer) if exact and all(map(quiet, before)) else None


def varies(cx: FnCtxt, e: ast.expr) -> bool:
    func = cx.current()
    subject = e.args[0] if isinstance(e, ast.Call) else e
    whole_self = func.receiver and isinstance(subject, ast.Name) and subject.id == func.params[0].name
    return whole_self or bool(cx.type_args) or func.node in cx.copies


def without_test(cx: FnCtxt, e: ast.expr, answer: bool, sure: bool = True) -> Fix:
    text, source = source_text(e), cx.errors.text_at(e)
    if varies(cx, e):
        return help_only(f"leave out `{text}`, which has one answer in each copy the compiler makes of this function")
    if not quiet(e) or not is_written(source, e):
        return help_only(f"leave out `{text}`, which is always {answer}")
    return left_out(text, answer, Answered(cx.current().node, source).edit(e, answer), sure)


def left_out(text: str, answer: bool, edit: Edit, sure: bool) -> Fix:
    done = f"write `{answer}` for" if edit.content == str(answer) else "leave out"
    applicability = Applicability.SAFE if sure else Applicability.UNSAFE
    return Fix(f"{done} `{text}`, which is always {answer}", applicability, (edit,))


def without_truth(cx: FnCtxt, e: ast.expr, answer: bool, sure: bool) -> Fix | None:
    source = cx.errors.text_at(e)
    if varies(cx, e) or not quiet(e) or not is_written(source, e):
        return None
    edit = Answered(cx.current().node, source).truth(e, answer)
    return None if edit is None else left_out(source_text(e), answer, edit, sure)
