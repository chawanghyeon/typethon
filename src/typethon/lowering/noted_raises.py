import ast
from collections.abc import Callable, Sequence

from typethon.lowering.except_groups import again, caught_all
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import named
from typethon.syntax.new_nodes import annotated_assign, assigning, called_method, loaded, store_name, subscripted
from typethon.syntax.rebinding import mentions
from typethon.syntax.statements import assigned_name, assigned_value, called_statement, is_block
from typethon.syntax.walk import walk
from typethon.validate.class_shape import methods_of
from typethon.validate.module import Module

NOTE = "add_note"


def noted(s: ast.AST, name: str) -> ast.Call | None:
    call = called_statement(s) if isinstance(s, ast.stmt) else None
    method = None if call is None else method_call(call)
    alone = call is not None and len(call.args) == 1 and not call.keywords
    if method is None or not alone or method[1].attr != NOTE or not named(method[1].value, (name,)):
        return None
    return None if held_elsewhere(call.args[0], name) else call


def notes_in(s: ast.stmt, name: str) -> list[ast.Call]:
    return [note for n in walk(s) if (note := noted(n, name)) is not None]


def held_elsewhere(tree: ast.AST, name: str, notes: Sequence[ast.Call] = ()) -> bool:
    fields = {n.value for n in walk(tree) if isinstance(n, ast.Attribute)}
    calls = [n for n in walk(tree) if isinstance(n, ast.Call) and n not in notes]
    called = {n.func.value for n in calls if isinstance(n.func, ast.Attribute)}
    return any(n not in fields or n in called for n in mentions(tree, name))


def made_at(block: list[ast.stmt], end: int, name: str) -> int | None:
    for i in range(end - 1, -1, -1):
        if assigned_name(block[i]) == name:
            return i if isinstance(assigned_value(block[i]), ast.Call) else None
        if held_elsewhere(block[i], name, notes_in(block[i], name)):
            return None
    return None


def raised_with(s: ast.Raise, notes: str, fresh: Callable[[], str]) -> ast.Try:
    caught, text = f"$n{fresh()}", f"$n{fresh()}"
    told = placed(ast.Expr(called_method(loaded(caught, s), NOTE, [loaded(text, s)], s)), s)
    said = placed(ast.For(store_name(text, s), loaded(notes, s), [told], []), s)
    return placed(ast.Try([s], [caught_all(caught, [said, again(s)], s)], [], []), s)


def note_raises(block: list[ast.stmt], fresh: Callable[[], str]) -> None:
    for i, s in reversed(list(enumerate(block))):
        if not isinstance(s, ast.Raise) or not isinstance(s.exc, ast.Name):
            continue
        start = made_at(block, i, s.exc.id)
        if start is None or (s.cause is not None and held_elsewhere(s.cause, s.exc.id)):
            continue
        notes = [note for later in block[start + 1 : i] for note in notes_in(later, s.exc.id)]
        if not notes:
            continue
        kept = f"$n{fresh()}"
        for note in notes:
            note.func = placed(ast.Attribute(loaded(kept, note.func), "append", ast.Load()), note.func)
        block[i] = raised_with(s, kept, fresh)
        texts = subscripted("list", loaded("str", s))
        empty = placed(ast.List([], ast.Load()), s)
        block.insert(start + 1, annotated_assign(assigning(kept, empty, s), texts))


def lower_noted_raises(module: Module, fresh: Callable[[], str]) -> None:
    methods = methods_of(module.classes)
    if any(m.name == NOTE for m in methods):
        return
    for func in [*module.funcs, *methods]:
        for node in list(walk(func)):
            for _, value in ast.iter_fields(node):
                if is_block(value):
                    note_raises(value, fresh)
