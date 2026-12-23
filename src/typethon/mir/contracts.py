import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span, help_only, inside_library, span_of
from typethon.middle.modes import relatives
from typethon.middle.program import Param, Program
from typethon.middle.special import CHANGING, SPECIAL
from typethon.middle.types import Mode, show
from typethon.syntax.astutil import every_arg
from typethon.syntax.contracts import written_contract

SAID = {
    Mode.INOUT: "declare it `inout[...]`, so the caller sees the change",
    Mode.OWN: "declare it `own[...]`, so the caller hands it over",
}


def wrapped(arg: ast.arg, mode: str, held: str) -> tuple[Edit, ...]:
    where = span_of(arg if arg.annotation is None else arg.annotation)
    end = Span(where.end_line, where.end_col, where.end_line, where.end_col, where.file)
    if arg.annotation is None:
        return (Edit(end, f": {mode}[{held}]"),)
    start = Span(where.line, where.col, where.line, where.col, where.file)
    return (Edit(start, f"{mode}["), Edit(end, "]"))


def written_args(prog: Program, func: str, name: str) -> list[ast.arg]:
    nodes = [prog.funcs[related].node for related in relatives(func, prog)]
    return [arg for node in nodes for arg in every_arg(node) if arg.arg == name]


def fixed_method(prog: Program, func: str) -> bool:
    method = func.rpartition(".")[2]
    return prog.funcs[func].owner is not None and method in SPECIAL and method not in CHANGING


def contract_fix(prog: Program, func: str, param: Param, mode: Mode) -> Fix:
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
