import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.special import ITEMS, RETURNS_SELF
from typethon.syntax.astutil import is_coroutine, placed
from typethon.syntax.contracts import lends_result
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.new_nodes import assigning, called_method, loaded, yielding_item
from typethon.syntax.walk import copied
from typethon.validate.generator_types import returns_itself, yields
from typethon.validate.module import Module

WRITE_NEXT = (
    "write `def __next__(self: inout[Self]) -> T:`, which raises `StopIteration` after the last item, "
    "or write `__iter__` as a generator that yields each item"
)


def steps(at: ast.FunctionDef, name: str) -> list[ast.stmt]:
    fetched = assigning(name, called_method(loaded("self", at), "__next__", [], at), at)
    ended = placed(ast.ExceptHandler(loaded("StopIteration", at), None, [placed(ast.Return(None), at)]), at)
    guarded = placed(ast.Try([fetched], [ended], [], []), at)
    body = [guarded, yielding_item(loaded(name, at), at)]
    return [placed(ast.While(placed(ast.Constant(True), at), body, []), at)]


def items_type(step: ast.FunctionDef) -> ast.expr:
    assert step.returns is not None
    return placed(ast.Subscript(loaded("Iterator", step), copied(step.returns), ast.Load()), step)


def check_step(cls: ast.ClassDef, step: ast.FunctionDef) -> None:
    problem = None
    if is_coroutine(step):
        problem = "is called by a plain loop, so it is not `async`", "write `__aiter__` and `async def __anext__`"
    elif yields(step):
        problem = (
            "gives one item at each call, so it has no `yield`",
            "return the item, and raise `StopIteration` after the last one",
        )
    elif lends_result(step):
        problem = (
            "hands its item over, so it does not return `borrow[...]`",
            "return `copy.deepcopy(...)` of a stored item",
        )
    if problem is not None:
        message = f"`__next__` of `{cls.name}` {problem[0]}"
        raise error_at(step, Code.INVALID_CLASS_DEFINITION, message, help_only(problem[1]))


def remaining_items(step: ast.FunctionDef, name: str) -> ast.FunctionDef:
    made = copied(step)
    made.name, made.returns, made.body = ITEMS, items_type(step), steps(step, name)
    return made


def loop_over_itself(begin: ast.FunctionDef, step: ast.FunctionDef, name: str) -> None:
    head = begin.body[:-1]
    if not head:
        begin.args.args[0].annotation = copied(step.args.args[0].annotation)
        vars(begin)[RETURNS_SELF] = True
    begin.returns, begin.type_comment = items_type(step), None
    begin.body = [*head, *steps(begin, name)]


def lower_iterator(cls: ast.ClassDef, fresh: Callable[[], str], errors: Diagnostics) -> None:
    methods = functions_by_name(cls.body)
    begin, step = methods.get("__iter__"), methods.get("__next__")
    itself = isinstance(begin, ast.FunctionDef) and returns_itself(begin)
    if isinstance(step, ast.FunctionDef) and step.returns is not None:
        check_step(cls, step)
        cls.body.append(remaining_items(step, f"$n{fresh()}"))
        if isinstance(begin, ast.FunctionDef) and itself:
            loop_over_itself(begin, step, f"$n{fresh()}")
    elif begin is not None and itself and "__next__" not in errors.members:
        message = f"`__iter__` of `{cls.name}` returns `self`, and `{cls.name}` has no `__next__`"
        raise error_at(begin, Code.INVALID_CLASS_DEFINITION, message, help_only(WRITE_NEXT))


def lower_iterators(module: Module, fresh: Callable[[], str], errors: Diagnostics) -> None:
    for cls in module.classes:
        with errors.within():
            lower_iterator(cls, fresh, errors)
