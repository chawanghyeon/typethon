import ast
from collections.abc import Mapping, Set
from dataclasses import dataclass, replace
from functools import cache

from typethon.codegen.c_names import c_function, ctype
from typethon.codegen.callables import (
    block_name,
    captured_arguments,
    captured_params,
    changes_captured,
    make_name,
    shown_function,
)
from typethon.codegen.exports import Crossing, exported_names
from typethon.codegen.intrinsics import c_string
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.python_calls import BY_NAME, called_by_name, passed_as, python_name, wrapper
from typethon.codegen.shelves import Shelf
from typethon.codegen.values import drop
from typethon.diagnostics.errors import top_of
from typethon.middle.function_names import LAMBDA, LOCALS, shown_name, starts
from typethon.middle.program import Func, Param, ParamKind, Program
from typethon.middle.types import BoxFnT, ClosureT
from typethon.mir.body import Body
from typethon.syntax.astutil import tree_text
from typethon.syntax.contracts import without_contracts
from typethon.syntax.imports import imported_by
from typethon.syntax.names import read_names
from typethon.syntax.statements import assignments
from typethon.syntax.walk import copied, walk

Written = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
FUTURE = "from __future__ import annotations\n"
STARS = {ParamKind.PACKED: "*", ParamKind.KWARGS: "**"}


@dataclass(frozen=True)
class Shown:
    closure: ClosureT
    func: Func
    written: Written | None
    captures: bool


@cache
def parsed(text: str) -> ast.Module:
    return ast.parse(text)


@cache
def functions_at(text: str) -> dict[tuple[int, int], Written]:
    return {(n.lineno, n.col_offset): n for n in walk(parsed(text)) if isinstance(n, Written)}


def parameters(a: ast.arguments) -> list[ast.arg]:
    ends = [found for found in (a.vararg, a.kwarg) if found is not None]
    return [*a.posonlyargs, *a.args, *a.kwonlyargs, *ends]


def written_function(prog: Program, func: Func) -> Written | None:
    top = top_of(prog.files, vars(func.node).get("file"))
    found = functions_at(top.text).get((func.node.lineno, func.node.col_offset))
    same = found is not None and {a.arg for a in parameters(found.args)} == {p.name for p in func.params}
    return found if same else None


def shown_as(prog: Program, t: ClosureT) -> Shown:
    func, lead = prog.funcs[t.func], len(captured_params(prog, t))
    own = replace(func, params=func.params[lead:])
    return Shown(t, own, written_function(prog, own), lead > 0)


def outermost(name: str) -> str:
    return name.partition(LOCALS)[0]


def signature_text(shown: Shown) -> str:
    if shown.written is None:
        params = [f"{p.name.replace('$', 'made__')}" for p in shown.func.params]
        return ", ".join([*params, *(["/"] if params else [])])
    return tree_text(without_contracts(copied(shown.written.args)))


def result_text(written: Written | None) -> str:
    returns = None if written is None or isinstance(written, ast.Lambda) else written.returns
    return "" if returns is None else f" -> {tree_text(without_contracts(copied(returns)))}"


def passed_on(p: Param) -> str:
    name = p.name.replace("$", "made__")
    return f"{name}={name}" if p.kind is ParamKind.KEYWORD else f"{STARS.get(p.kind, '')}{name}"


def shell_source(prog: Program, shown: Shown) -> str:
    func = shown.func
    name = shown_name(func.name)
    local = "made__lambda" if name == LAMBDA else name
    doc = (
        ast.get_docstring(shown.written, clean=False)
        if isinstance(shown.written, ast.FunctionDef | ast.AsyncFunctionDef)
        else None
    )
    named = LOCALS.join(shown_name(part) for part in func.name.split(LOCALS) if not starts(part))
    start, wait = ("async ", "await ") if func.coroutine else ("", "")
    lines = [
        "def made__shell(made__call):",
        f"    {start}def {local}({signature_text(shown)}){result_text(shown.written)}:",
        *([] if doc is None else [f"        {doc!r}"]),
        f"        return {wait}made__call({', '.join(map(passed_on, func.params))})",
        *([] if local == name else [f"    {local}.__name__ = {name!r}"]),
        f"    {local}.__qualname__ = {named!r}",
        f"    return {local}",
    ]
    return (FUTURE if prog.postponed else "") + "\n".join(lines)


def names_wanted(written: Written) -> set[str]:
    returns = None if isinstance(written, ast.Lambda) else written.returns
    parts = [without_contracts(copied(part)) for part in (written.args, returns) if part is not None]
    nodes = [n for part in parts for n in walk(part)]
    quoted = {n.value for n in nodes if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return quoted.union(*map(read_names, parts))


def bindings(tree: ast.Module) -> dict[str, ast.stmt]:
    loaded = [s for s in tree.body if isinstance(s, ast.Import | ast.ImportFrom)]
    return {i.local: s for s in loaded for i in imported_by(s)} | assignments(tree.body)


def needed(wanted: Set[str], binds: Mapping[str, ast.stmt], known: Set[str]) -> dict[str, ast.stmt]:
    found, waiting = dict[str, ast.stmt](), [*wanted]
    while waiting:
        name = waiting.pop()
        if name in binds and name not in found and name not in known:
            found[name] = binds[name]
            waiting += read_names(binds[name])
    return found


def trimmed(s: ast.stmt, names: Set[str]) -> str:
    if isinstance(s, ast.Import | ast.ImportFrom):
        s = copied(s)
        s.names = [a for a in s.names if (a.asname or a.name.partition(".")[0]) in names]
    return tree_text(s)


def room_source(prog: Program, shown: list[Shown]) -> str:
    known = set(exported_names(prog, [*prog.constants, *prog.classes, *prog.records, *prog.enums]))
    lines = list[str]()
    for file in dict.fromkeys(vars(s.func.node).get("file") for s in shown):
        binds = bindings(parsed(top_of(prog.files, file).text))
        written = [s.written for s in shown if s.written is not None and vars(s.func.node).get("file") == file]
        found = needed(set[str]().union(*map(names_wanted, written)), binds, known)
        lines += [trimmed(s, found.keys()) for s in dict.fromkeys(binds.values()) if s in found.values()]
    return "\n".join(lines)


def shell_name(t: ClosureT) -> str:
    return "tt_py_shell_" + c_function(t.func)[3:]


def called_inside(prog: Program, shown: Shown, body: Body, uses: ModuleUses) -> list[str]:
    t, name, k = shown.closure, python_name(shown.func), block_name(shown.closure)
    entry = called_by_name(shown.func)
    held = f" {k} *c = ({k} *)((tt_py_closed *)self)->block;"
    lead = tuple(captured_arguments(prog, t, True))
    if not changes_captured(prog, t):
        return [wrapper(shown.func, body, uses, replace(entry, head=entry.head + held, lead=lead))]
    inside = entry.head.replace(name, f"{name}_inside", 1)
    return [
        wrapper(shown.func, body, uses, replace(entry, head=inside + held, lead=lead)),
        f"{entry.head}{held} if (!tt_py_enter(&c->entered)) return NULL; "
        f"PyObject *r = {name}_inside(self, args, nargs, kw); tt_py_leave(&c->entered); return r; }}",
    ]


def given_out(shown: Shown, uses: ModuleUses) -> list[str]:
    t, shell = shown.closure, shell_name(shown.closure)
    box = BoxFnT(t.sig)
    head = f"static void *{shown_function(t)}(void *p) {{ {ctype(box)} b = p;"
    if not shown.captures:
        return [f"{head} return tt_py_shell_once(&{shell}, &b->origin); }}"]
    held = f"{{.block = p, .place = &(({block_name(t)} *)p)->given, .see = {shell}_see, .leave = {shell}_leave}}"
    see = uses.visits.see(box, "&b")
    return [
        f"static int {shell}_see(void *p, tt_py_seer *s) {{ {ctype(box)} b = p; {see} return 0; }}",
        f"static void {shell}_leave(void *p) {{ {ctype(box)} b = p; {drop(box, '&b')} }}",
        f"{head} return tt_py_shell_around(&{shell}, (tt_py_closed){held}, &b->refs); }}",
    ]


class Shells:
    def __init__(self, prog: Program, crossing: Crossing, shelf: Shelf) -> None:
        self.prog, self.shelf = prog, shelf
        self.shown = [shown_as(prog, t) for t in crossing.shown]
        self.rooms = shelf.grouped([(outermost(s.closure.func), s) for s in self.shown])

    def source(self, funcs: list[Func], bodies: Mapping[str, Body], uses: ModuleUses) -> list[str]:
        if not self.shown:
            return []
        made = {f.name for f in funcs}
        lines = [f"static tt_py_room tt_py_rooms[{len(self.rooms)}];"]
        for k, (_, shown) in enumerate(self.rooms):
            for s in shown:
                body = bodies[s.func.name]
                if s.captures:
                    lines += called_inside(self.prog, s, body, uses)
                elif s.func.name not in made:
                    lines.append(wrapper(s.func, body, uses))
                lines += [self.shell(s, k), *given_out(s, uses)]
        return lines

    def shell(self, s: Shown, room: int) -> str:
        source, name = c_string(shell_source(self.prog, s))[0], shown_name(s.func.name)
        call = f'{{"{name}", {passed_as(s.func)}, {BY_NAME}, NULL}}'
        return f"static tt_py_shell {shell_name(s.closure)} = {{{source}, &tt_py_rooms[{room}], {call}, NULL}};"

    def made(self, funcs: list[Func]) -> str:
        public = {f.name for f in funcs}
        calls = [
            f"tt_py_room_made(&tt_py_rooms[{k}], {at}, {c_string(room_source(self.prog, shown))[0]})"
            for k, (at, shown) in enumerate(self.rooms)
        ]
        calls += [
            f'tt_py_show_shell({at}, "{s.func.name}", {shown_function(s.closure)}({make_name(s.closure)}()))'
            for at, shown in self.rooms
            for s in shown
            if s.func.name in public
        ]
        return "".join(f" || !{call}" for call in calls)
