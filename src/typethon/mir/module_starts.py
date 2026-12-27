import ast
from dataclasses import replace

from typethon.middle.bundle import LOADED, Bundle, Start
from typethon.middle.function_names import INIT
from typethon.middle.program import Func, Program
from typethon.middle.types import Kind, is_copy
from typethon.syntax.astutil import in_library, placed


def grouped(bundle: Bundle, body: list[ast.stmt]) -> dict[Start, list[ast.stmt]]:
    found: dict[Start, list[ast.stmt]] = {LOADED: []}
    start = LOADED
    for node in body:
        name = "" if in_library(node) else bundle.tagged(node)
        start = (name, bundle.files[name].segment(vars(node).get("rank", 0))) if name else start
        found.setdefault(LOADED if in_library(node) else start, []).append(node)
    return {start: held for start, held in found.items() if held}


def split_start(prog: Program, broken: set[ast.AST]) -> None:
    whole, bundle = prog.funcs.get(INIT), prog.bundle
    if whole is None or whole.node in broken:
        return
    if bundle.idle:
        whole.node.body = [node for node in whole.node.body if bundle.tagged(node) not in bundle.idle]
    if not bundle.several:
        return
    shared = {name for name, var in whole.vars.items() if var.kind is Kind.GLOBAL}
    made: dict[str, Func] = {}
    built = set[str]()
    for number, (start, body) in enumerate(grouped(bundle, whole.node.body).items()):
        name = f"{INIT}{number}"
        first = set[str]().union(*map(prog.bindings.targets, body)) & shared - built
        built |= first
        node = placed(ast.FunctionDef(name, whole.node.args, body, [], whole.node.returns), body[0])
        lent = {other for other in shared - first if not is_copy(whole.vars[other].type)}
        made[name] = replace(whole, name=name, node=node, mutable_borrows=whole.mutable_borrows | lent)
        bundle.starts[name], bundle.given[name] = start, first
    others = {name: func for name, func in prog.funcs.items() if name != INIT}
    prog.funcs = made | others
    prog.runs_first = (*made, *(name for name in prog.runs_first if name != INIT))
