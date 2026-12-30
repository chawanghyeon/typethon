import ast
from collections.abc import Callable

from typethon.lowering.except_groups import again, caught_all
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import named
from typethon.syntax.new_nodes import assigning, loaded
from typethon.syntax.rebinding import mentions
from typethon.syntax.statements import assigned_name, assigned_value, called_statement, is_block
from typethon.syntax.walk import walk
from typethon.validate.class_shape import methods_of
from typethon.validate.module import Module

NOTE = "add_note"


def noted(s: ast.stmt, name: str) -> ast.Call | None:
    call = called_statement(s)
    method = None if call is None else method_call(call)
    alone = call is not None and len(call.args) == 1 and not call.keywords
    if method is None or not alone or method[1].attr != NOTE or not named(method[1].value, (name,)):
        return None
    return None if held_elsewhere(call.args[0], name) else call


def held_elsewhere(tree: ast.AST, name: str) -> bool:
    fields = {n.value for n in walk(tree) if isinstance(n, ast.Attribute)}
    called = {n.func.value for n in walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    return any(n not in fields or n in called for n in mentions(tree, name))


def made_at(block: list[ast.stmt], end: int, name: str) -> int | None:
    for i in range(end - 1, -1, -1):
        if assigned_name(block[i]) == name:
            return i if isinstance(assigned_value(block[i]), ast.Call) else None
        if noted(block[i], name) is None and held_elsewhere(block[i], name):
            return None
    return None


def raised_with(s: ast.Raise, notes: list[ast.Call], fresh: Callable[[], str]) -> ast.Try:
    caught = f"$n{fresh()}"
    for note in notes:
        assert isinstance(note.func, ast.Attribute)
        note.func.value = loaded(caught, note.func.value)
    said: list[ast.stmt] = [placed(ast.Expr(note), note) for note in notes]
    return placed(ast.Try([s], [caught_all(caught, [*said, again(s)], s)], [], []), s)


def note_raises(block: list[ast.stmt], fresh: Callable[[], str]) -> None:
    for i, s in enumerate(block):
        if not isinstance(s, ast.Raise) or not isinstance(s.exc, ast.Name):
            continue
        start = made_at(block, i, s.exc.id)
        if start is None or (s.cause is not None and held_elsewhere(s.cause, s.exc.id)):
            continue
        notes: list[ast.Call] = []
        for j in range(start + 1, i):
            note = noted(block[j], s.exc.id)
            if note is not None:
                text = f"$n{fresh()}"
                block[j] = assigning(text, note.args[0], note)
                note.args = [loaded(text, note.args[0])]
                notes.append(note)
        if notes:
            block[i] = raised_with(s, notes, fresh)


def lower_noted_raises(module: Module, fresh: Callable[[], str]) -> None:
    methods = methods_of(module.classes)
    if any(m.name == NOTE for m in methods):
        return
    for func in [*module.funcs, *methods]:
        for node in list(walk(func)):
            for _, value in ast.iter_fields(node):
                if is_block(value):
                    note_raises(value, fresh)
