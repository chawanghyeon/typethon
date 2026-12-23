import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, deleted_lines, replaced
from typethon.syntax.astutil import impure, is_block, parents_in, source_text, stands_for

LOOSE = (ast.BoolOp, ast.IfExp, ast.Lambda, ast.NamedExpr)


def enclosed(e: ast.expr) -> str:
    text = source_text(e)
    return f"({text})" if isinstance(stands_for(e), LOOSE) else text


def without_operand(whole: ast.BoolOp, e: ast.expr) -> Edit:
    word = " or " if isinstance(whole.op, ast.Or) else " and "
    kept = [v for v in whole.values if v is not e]
    return replaced(whole, word.join(map(enclosed, kept)) if len(kept) > 1 else source_text(kept[0]))


def without_statement(s: ast.stmt, owner: ast.AST | None) -> Edit | None:
    blocks = [v for v in vars(owner).values() if is_block(v)] if owner is not None else []
    return deleted_lines(s) if any(s in block and len(block) > 1 for block in blocks) else None


def edit_without(e: ast.expr, answer: bool, parents: dict[ast.AST, ast.AST]) -> Edit | None:
    held = parents.get(e)
    if held is None or type(stands_for(held)) is not type(held):
        return None
    if isinstance(held, ast.BoolOp):
        return without_operand(held, e) if answer is isinstance(held.op, ast.And) else None
    if isinstance(held, ast.IfExp) and held.test is e:
        return replaced(held, enclosed(held.body if answer else held.orelse))
    if (isinstance(held, ast.Assert) and answer) or (isinstance(held, ast.If) and not answer and not held.orelse):
        return without_statement(held, parents.get(held))
    return None


def without_test(e: ast.expr, answer: bool, function: ast.AST) -> Fix:
    message = f"leave out `{source_text(e)}`, which is always {answer}"
    edit = None if impure(e) else edit_without(e, answer, parents_in(function))
    return Fix(message, Applicability.DISPLAY, ()) if edit is None else Fix(message, Applicability.SAFE, (edit,))
