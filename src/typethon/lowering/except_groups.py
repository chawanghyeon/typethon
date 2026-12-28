import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.lowering.contexts import leaving
from typethon.middle.types import BASE_GROUP, CATCH_ALL, GROUP_CLOSE, GROUP_KEEP, GROUP_OPEN, GROUP_TAKE
from typethon.syntax.astutil import placed
from typethon.syntax.flow import may_fall_off
from typethon.syntax.new_nodes import assigning, called, deleting, loaded
from typethon.syntax.walk import Transformer
from typethon.validate.class_shape import methods_of
from typethon.validate.module import Module


def step(name: str, args: list[ast.expr], at: ast.AST) -> ast.stmt:
    return placed(ast.Expr(called(name, args, at)), at)


def again(at: ast.AST) -> ast.stmt:
    return placed(ast.Raise(None, None), at)


def caught_all(name: str, body: list[ast.stmt], at: ast.AST) -> ast.ExceptHandler:
    return placed(ast.ExceptHandler(loaded(CATCH_ALL, at), name, body), at)


def stays_in_clause(body: list[ast.stmt]) -> None:
    for s in body:
        found = leaving(s, False)
        if found is not None:
            word = type(found).__name__.lower()
            raise error_at(
                found,
                Code.INVALID_EXCEPT,
                f"`{word}` cannot leave an `except*` block, as another clause may still have to run",
                help_only(f"set a variable there and `{word}` after the `try`"),
            )


class GroupRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str]) -> None:
        self.fresh = fresh

    def hidden(self) -> str:
        return f"$g{self.fresh()}"

    def visit_TryStar(self, node: ast.TryStar) -> ast.Try:
        self.generic_visit(node)
        for handler in node.handlers:
            stays_in_clause(handler.body)
        caught, state = self.hidden(), self.hidden()
        opened = assigning(state, called(GROUP_OPEN, [loaded(caught, node)], node), node)
        alone = len(node.handlers) == 1
        clauses = [self.clause(handler, state, alone) for handler in node.handlers]
        body = [opened, *clauses, step(GROUP_CLOSE, [loaded(state, node)], node), deleting(state, node)]
        if not any(may_fall_off(handler.body) for handler in node.handlers):
            body.append(again(node))
        return placed(ast.Try(node.body, [caught_all(caught, body, node)], node.orelse, node.finalbody), node)

    def clause(self, handler: ast.ExceptHandler, state: str, alone: bool) -> ast.stmt:
        assert handler.type is not None
        raised = self.hidden()
        take = step(GROUP_TAKE, [loaded(state, handler), handler.type], handler)
        held = placed(ast.ExceptHandler(loaded(BASE_GROUP, handler), handler.name, handler.body), handler)
        inner = placed(ast.Try([take], [held], [again(handler)] if alone else [], []), handler)
        kept = [step(GROUP_KEEP, [loaded(state, handler), loaded(raised, handler)], handler)]
        if alone:
            kept += [step(GROUP_CLOSE, [loaded(state, handler)], handler), again(handler)]
        return placed(ast.Try([inner], [caught_all(raised, kept, handler)], [], []), handler)


def lower_groups(module: Module, fresh: Callable[[], str], errors: Diagnostics) -> None:
    for func in [*module.funcs, *methods_of(module.classes)]:
        with errors.within():
            GroupRewriter(fresh).generic_visit(func)
