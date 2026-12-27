import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.exceptions import ancestors
from typethon.middle.program import DerivedFn, Rewrite
from typethon.middle.types import (
    BASE_GROUP,
    CATCH_ALL,
    EXCEPTION,
    GROUP_CLOSE,
    GROUP_HALF,
    GROUP_KEEP,
    GROUP_MADE,
    GROUP_OPEN,
    GROUP_TAKE,
    GROUPS,
    NONE,
    STR,
    ListT,
    LitT,
    Mode,
    OptT,
    Type,
    VarTupleT,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import starred
from typethon.syntax.new_nodes import called, called_method, part_of, tuple_of
from typethon.typeck.arguments import arity, no_keywords, typed_arguments
from typethon.typeck.method_calls import receive, rewrite_as
from typethon.typeck.narrowing import RAISED, path_key
from typethon.typeck.open_objects import names_outside
from typethon.typeck.places import reads_of
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import known_missing

GROUP_STEPS: dict[str, tuple[Mode, ...]] = {
    GROUP_OPEN: (Mode.READ,),
    GROUP_TAKE: (Mode.INOUT,),
    GROUP_KEEP: (Mode.INOUT, Mode.READ),
    GROUP_CLOSE: (Mode.INOUT,),
}
MATCHING, OTHERS = "$matching", "$others"
HALVES = {"subgroup": (1, 0), MATCHING: (1, 1), OTHERS: (0, 1)}
GROUP_METHODS = ("split", "derive", *HALVES)


def known_exception(cx: FnCtxt, node: ast.AST, name: str) -> None:
    if not cx.exceptions.holds(name) and name != CATCH_ALL:
        known_missing(cx, name)
        names = ", ".join(cx.exceptions.known)
        raise error_at(
            node,
            Code.INVALID_RAISE,
            f"`{name}` is not an exception typethon knows",
            help_only(f"use one of {names} or an exception class"),
        )


def caught_as(cx: FnCtxt, value: ast.expr) -> tuple[str, ...]:
    tested = cx.narrowed.get(f"{path_key(cx, value)}{RAISED}")
    if isinstance(tested, LitT):
        return tuple(map(str, tested.values))
    handler = cx.bindings.caught_by(value)
    return () if handler is None else cx.catches.get(handler, ())


def never_one_of(cx: FnCtxt, value: ast.expr, owners: tuple[str, ...]) -> bool:
    pairs = [(owner, name) for owner in owners for name in caught_as(cx, value)]
    related = [n in ancestors(o, cx.exceptions) or o in ancestors(n, cx.exceptions) for o, n in pairs]
    return bool(pairs) and not any(related)


def named_errors(cx: FnCtxt, e: ast.expr) -> list[ast.Name]:
    parts = e.elts if isinstance(e, ast.Tuple) else [e]
    names = [part for part in parts if isinstance(part, ast.Name) and part.id not in cx.funcs]
    if len(names) != len(parts):
        return []
    for name in names:
        known_exception(cx, name, name.id)
    return names


def indexes_of(cx: FnCtxt, names: list[ast.Name]) -> tuple[int, ...]:
    every = cx.exceptions.every()
    return tuple(every.index(name.id) for name in names)


def refuse_outside(cx: FnCtxt, classes: list[ast.expr]) -> None:
    for e in classes:
        if names_outside(cx, e):
            text = source_text(e)
            raise error_at(
                e,
                Code.INVALID_EXCEPT,
                f"`except*` cannot take `{text}`, a class of a Python package",
                help_only(f"catch it with `except {text}:`, or do this in a Python file"),
            )


def clause_errors(cx: FnCtxt, e: ast.expr) -> tuple[int, ...]:
    refuse_outside(cx, e.elts if isinstance(e, ast.Tuple) else [e])
    names = named_errors(cx, e)
    if not names:
        raise error_at(
            e,
            Code.INVALID_EXCEPT,
            "`except*` takes an exception class or a tuple of them, as in `except* (KeyError, IndexError):`",
        )
    for name in names:
        if BASE_GROUP in ancestors(name.id, cx.exceptions):
            raise error_at(
                name,
                Code.INVALID_EXCEPT,
                f"`except*` catches the exceptions inside a group, so it cannot name `{name.id}` itself",
                help_only(f"write `except {name.id}`, or name the classes of the exceptions inside"),
            )
    return indexes_of(cx, names)


def group_step(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    given: tuple[int, ...] = ()
    if name == GROUP_TAKE:
        given = clause_errors(cx, e.args[1])
        cx.arguments[e] = e.args[:1]
    typed_arguments(cx, e, [(EXCEPTION, use) for use in GROUP_STEPS[name]], "`except*`")
    cx.calls[e] = DerivedFn(name, given)
    return EXCEPTION if name == GROUP_OPEN else NONE


def misshapen_group(node: ast.AST, name: str, code: Code) -> CompileError:
    return error_at(
        node,
        code,
        f"`{name}` takes its message and the list of its exceptions",
        help_only(f'write `{name}("message", [first, second])`'),
    )


def new_group(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if starred(e.args) or len(e.args) != 2:
        raise misshapen_group(e, name, Code.INVALID_ARGUMENTS)
    message, items = e.args
    if cx.enter.expr(cx, message, STR, Mode.READ) != STR:
        raise error_at(message, Code.INVALID_ARGUMENT_TYPE, f"the message of an `{name}` is a str")
    wanted = VarTupleT(EXCEPTION) if isinstance(items, ast.Tuple) else ListT(EXCEPTION)
    t = cx.enter.expr(cx, items, wanted, Mode.READ)
    if not isinstance(t, ListT) or t.elem != EXCEPTION:
        raise error_at(
            items,
            Code.INVALID_ARGUMENT_TYPE,
            f"the second argument of `{name}` is a list of exceptions, got {show(t)}",
            help_only("write the exceptions in `[...]`, or pass a `list[Exception]`"),
        )
    cx.calls[e] = DerivedFn(GROUP_MADE, (int(name == BASE_GROUP), int(isinstance(t, VarTupleT))))
    return EXCEPTION


def group_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    if never_one_of(cx, f.value, GROUPS):
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"only an `ExceptionGroup` has the method `{name}`")
    no_keywords(e)
    arity(e, e.args, 1, f"`{name}`")
    if name in HALVES:
        return group_half(cx, e, f, name)
    cx.calls[e] = DerivedFn(name)
    return split_group(cx, e, f) if name == "split" else derived_group(cx, e, f)


def group_half(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    names = named_errors(cx, e.args[0])
    if not names:
        shown = source_text(f.value)
        raise error_at(
            e.args[0],
            Code.INVALID_ARGUMENT_TYPE,
            "a group is split here by an exception class or a tuple of them, not by a function",
            help_only(f"test each one in a loop over `{shown}.exceptions`"),
        )
    receive(cx, f.value, EXCEPTION, Mode.READ)
    cx.receivers.add(e)
    cx.arguments[e] = []
    cx.calls[e] = DerivedFn(GROUP_HALF, (*HALVES[name], *indexes_of(cx, names)))
    return OptT(EXCEPTION)


def split_group(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    first, second = reads_of(cx, f.value, 2)
    matching = called_method(first, MATCHING, [e.args[0]], e)
    others = called_method(second, OTHERS, [cx.bindings.copied(e.args[0])], e)
    pair = tuple_of([matching, others], e)
    cx.enter.expr(cx, pair, None, Mode.OWN)
    return rewrite_as(cx, e, Rewrite(pair))


def derived_group(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    made = called(BASE_GROUP, [part_of(f.value, "message", e), e.args[0]], e)
    cx.enter.expr(cx, made, None, Mode.OWN)
    return rewrite_as(cx, e, Rewrite(made))
