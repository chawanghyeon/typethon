import ast
import re
from dataclasses import replace
from typing import Protocol

from typethon.diagnostics.errors import (
    PLAIN_WORD,
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    Span,
    help_only,
    inside_library,
    span_of,
)
from typethon.middle.program import Class, Func, Param
from typethon.middle.special import CHANGING, SPECIAL, family
from typethon.middle.types import NONE, BoxFnT, ClosureT, CoroT, DynT, FnT, IterT, Mode, TaskT, Type, holds_loans, show
from typethon.syntax.astutil import every_arg
from typethon.syntax.contracts import written_contract

DOTTED = re.compile(r"\b([a-z_][\w.]*)\.([A-Za-z]\w*)")
KEEPS = "this keeps `{name}`, which the caller only lends"
MODULE_OF = {
    "Any": "typing",
    "Literal": "typing",
    "NoReturn": "typing",
    "Callable": "collections.abc",
    "Iterator": "collections.abc",
    "AsyncIterator": "collections.abc",
    "date": "datetime",
    "time": "datetime",
    "datetime": "datetime",
    "timedelta": "datetime",
    "timezone": "datetime",
    "tzinfo": "datetime",
    "ZoneInfo": "zoneinfo",
    "Decimal": "decimal",
    "UUID": "uuid",
    "Path": "pathlib",
}
SAID = {
    Mode.INOUT: "declare it `inout[...]`, so the caller sees the change",
    Mode.OWN: "declare it `own[...]`, so the caller hands it over",
}


class Signatures(Protocol):
    funcs: dict[str, Func]
    classes: dict[str, Class]


def nameable(t: Type) -> bool:
    return t != NONE and not holds_loans(t) and not isinstance(t, FnT | ClosureT | BoxFnT | CoroT | TaskT | IterT)


def type_fix(errors: Diagnostics, edit: Edit, what: str) -> Fix:
    message = f"write {what}: `{edit.content.strip(' =')}`"
    plain = re.sub(r"'[^']*'", "", edit.content)
    homes = {**MODULE_OF, **errors.homes, **{name: module for module, name in DOTTED.findall(plain)}}
    used = dict.fromkeys(PLAIN_WORD.findall(DOTTED.sub(r"\2", plain)))
    needs = tuple((homes[name], name) for name in used if name in homes)
    edit = replace(edit, content=DOTTED.sub(r"\2", edit.content))
    return Fix(message, Applicability.SAFE, (edit,), needs)


def wrapped(arg: ast.arg, mode: str, held: str) -> tuple[Edit, ...]:
    where = span_of(arg if arg.annotation is None else arg.annotation)
    end = Span(where.end_line, where.end_col, where.end_line, where.end_col, where.file)
    if arg.annotation is None:
        return (Edit(end, f": {mode}[{held}]"),)
    start = Span(where.line, where.col, where.line, where.col, where.file)
    return (Edit(start, f"{mode}["), Edit(end, "]"))


def relatives(func: str, prog: Signatures) -> list[str]:
    owner, _, method = func.rpartition(".")
    if owner not in prog.classes:
        return [func]
    root = owner
    while (base := prog.classes[root].base) is not None and f"{base}.{method}" in prog.funcs:
        root = base
    return [f"{name}.{method}" for name in family(prog.classes, DynT(root)) if f"{name}.{method}" in prog.funcs]


def written_args(prog: Signatures, func: str, name: str) -> list[ast.arg]:
    nodes = [prog.funcs[related].node for related in relatives(func, prog)]
    return [arg for node in nodes for arg in every_arg(node) if arg.arg == name]


def fixed_method(prog: Signatures, func: str) -> bool:
    method = func.rpartition(".")[2]
    return prog.funcs[func].owner is not None and method in SPECIAL and method not in CHANGING


def contract_fix(prog: Signatures, func: str, param: Param, mode: Mode) -> Fix:
    if fixed_method(prog, func):
        return help_only(f"CPython calls `{func.rpartition('.')[2]}` with objects others hold; work on a copy")
    if mode is Mode.INOUT and param.default is not None:
        return help_only("an `inout[...]` parameter has no default; take the value from every caller")
    if prog.funcs[func].lam:
        return help_only("a `Callable[...]` lends its arguments read-only; call a function that takes `inout[...]`")
    receives = prog.funcs[func].receiver and prog.funcs[func].params[0] is param
    held = "Self" if receives else show(param.type)
    args = [arg for arg in written_args(prog, func, param.name) if not inside_library(arg)]
    bare = [arg for arg in args if arg.annotation is None or written_contract(arg.annotation)[0] is None]
    edits = dict.fromkeys(edit for arg in bare for edit in wrapped(arg, mode.value, held))
    needs = [("typethon", mode.value)]
    needs += [("typing", "Self")] if receives and any(arg.annotation is None for arg in bare) else []
    return Fix(SAID[mode], Applicability.SAFE if edits else Applicability.DISPLAY, tuple(edits), tuple(needs))
