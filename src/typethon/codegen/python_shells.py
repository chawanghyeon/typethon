import ast
from collections.abc import Collection, Iterable, Mapping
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
from typethon.codegen.emit_func import value_name
from typethon.codegen.exports import Crossing, exported
from typethon.codegen.intrinsics import c_string
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.python_calls import BY_NAME, called_by_name, passed_as, python_name, wrapper
from typethon.codegen.shell_names import Room, names_quoted, names_read, parsed
from typethon.codegen.shelves import Shelf
from typethon.codegen.values import drop
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only, top_of
from typethon.middle.function_names import LAMBDA, LOCALS, WRAPPER, Wrapper, shown_name, starts
from typethon.middle.program import Func, Param, ParamKind, Program
from typethon.middle.types import BoxFnT, ClosureT
from typethon.mir.body import Body
from typethon.syntax.arguments import defaults_by_name, keyword_defaults, positional_defaults
from typethon.syntax.astutil import tree_text
from typethon.syntax.contracts import without_contracts
from typethon.syntax.names import texts_in
from typethon.syntax.walk import copied, walk

Written = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda
FUTURE = "from __future__ import annotations\n"
Place = tuple[int | None, int, int]
STARS = {ParamKind.PACKED: "*", ParamKind.KWARGS: "**"}


@dataclass(frozen=True)
class Shown:
    closure: ClosureT
    func: Func
    written: Written | None
    file: int | None
    captures: bool
    name: str


@cache
def functions_at(text: str) -> dict[tuple[int, int], Written]:
    return {(n.lineno, n.col_offset): n for n in walk(parsed(text)) if isinstance(n, Written)}


def parameters(a: ast.arguments) -> list[ast.arg]:
    ends = [found for found in (a.vararg, a.kwarg) if found is not None]
    return [*a.posonlyargs, *a.args, *a.kwonlyargs, *ends]


def places(func: Func) -> list[Place]:
    own, outer = (vars(func.node).get("file"), func.node.lineno, func.node.col_offset), wrapped_by(func)
    if outer is None:
        return [own]
    return [own, *outer.at] if outer.wraps else [*outer.at, own]


def wrapped_by(func: Func) -> Wrapper | None:
    return vars(func.node).get(WRAPPER)


def written_function(prog: Program, func: Func) -> tuple[Written | None, int | None]:
    names = {p.name for p in func.params}
    for file, line, column in places(func):
        found = functions_at(top_of(prog.files, file).text).get((line, column))
        if found is not None and {a.arg for a in parameters(found.args)} == names:
            return found, file
    return None, vars(func.node).get("file")


def shown_as(prog: Program, crossing: Crossing, t: ClosureT) -> Shown:
    func, lead, meant = prog.funcs[t.func], len(captured_params(prog, t)), crossing.meant.get(t.func)
    if meant and not (lead and meant.coroutine):
        written, file = written_function(prog, meant)
        if written:
            return Shown(t, meant, written, file, lead > 0, t.func if lead else meant.name)
    own = replace(func, params=func.params[lead:])
    return Shown(t, own, *written_function(prog, own), lead > 0, t.func)


def by_name(shown: list[Shown]) -> dict[str, Shown]:
    return {s.name: s for s in shown}


def outermost(name: str) -> str:
    return name.partition(LOCALS)[0]


def spelled(shown: Shown) -> tuple[ast.arguments, ast.expr | None]:
    params, written = shown.func.params, shown.written
    if written is None:
        plain = [ast.arg(p.name.replace("$", "made__")) for p in params]
        return ast.arguments(plain, [], None, [], [], None, []), None
    values = {p.name: p.default for p in params}

    def given(p: ast.arg, e: ast.expr) -> ast.expr:
        value = values.get(p.arg)
        return e if value is None or names_read(value) or not names_read(e) else copied(value)

    args = without_contracts(copied(written.args))
    assert isinstance(args, ast.arguments)
    args.defaults = [given(p, e) for p, e in positional_defaults(args) if e is not None]
    args.kw_defaults = [e and given(p, e) for p, e in keyword_defaults(args)]
    returns = None if isinstance(written, ast.Lambda) else copied(written.returns)
    kept = returns and without_contracts(returns)
    return args, kept if isinstance(kept, ast.expr) else None


def signature_text(shown: Shown) -> str:
    args, returns = spelled(shown)
    return f"({tree_text(args)}){'' if returns is None else f' -> {tree_text(returns)}'}"


def passed_on(p: Param) -> str:
    name = p.name.replace("$", "made__")
    return f"{name}={name}" if p.kind is ParamKind.KEYWORD else f"{STARS.get(p.kind, '')}{name}"


def titled(shown: Shown) -> tuple[str, str, str | None]:
    func, written, outer = shown.func, shown.written, wrapped_by(shown.func)
    if outer is not None:
        return outer.name, outer.path, outer.doc
    doc = ast.get_docstring(written, clean=False) if written and not isinstance(written, ast.Lambda) else None
    path = LOCALS.join(shown_name(part) for part in func.name.split(LOCALS) if not starts(part))
    return shown_name(func.name), path, doc


def notes_in(shown: Shown) -> list[ast.expr]:
    args, returns = spelled(shown)
    return [e for e in (*(a.annotation for a in parameters(args)), returns) if e is not None]


def python_lines(room: Room, lines: Iterable[str], notes: Iterable[ast.expr] = ()) -> str:
    return (FUTURE if room.postponed(notes) else "") + "\n".join(lines)


def shell_source(room: Room, shown: Shown) -> str:
    func, (name, path, doc) = shown.func, titled(shown)
    local = "made__lambda" if name == LAMBDA else name
    start, wait = ("async ", "await ") if func.coroutine else ("", "")
    lines = [
        "def made__shell(made__call):",
        f"    {start}def {local}{signature_text(shown)}:",
        *([] if doc is None else [f"        {doc!r}"]),
        f"        return {wait}made__call({', '.join(map(passed_on, func.params))})",
        *([] if local == name else [f"    {local}.__name__ = {name!r}"]),
        f"    {local}.__qualname__ = {path!r}",
        f"    return {local}",
    ]
    return python_lines(room, lines, notes_in(shown))


def names_wanted(shown: Shown) -> tuple[set[str], set[str]]:
    noted = notes_in(shown)
    values = [e for e in defaults_by_name(spelled(shown)[0]).values() if e is not None]
    names = set[str]().union(*map(names_read, [*noted, *values]))
    return names, set[str]().union(*map(names_quoted, texts_in(noted))) - names


def shell_name(shown: Shown) -> str:
    return "tt_py_shell_" + c_function(shown.name)[3:]


def entered_as(shown: Shown) -> Func:
    return replace(shown.func, name=shown.name)


def called_inside(prog: Program, shown: Shown, body: Body, uses: ModuleUses) -> list[str]:
    t, name, k = shown.closure, python_name(entered_as(shown)), block_name(shown.closure)
    entry = called_by_name(entered_as(shown))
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
    t, shell = shown.closure, shell_name(shown)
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


def kept_rows(room: Room) -> str:
    if not room.loaded:
        return "{0}"
    rows = ", ".join(f"{{{c_string(name)[0]}, &{value_name(own)}.o}}" for name, own in room.loaded.items())
    late = c_string(python_lines(room, room.late.values()))[0] if room.late else "NULL"
    return f"{{.kept = (const tt_py_kept[]){{{rows}, {{NULL, NULL}}}}, .late = {late}}}"


class Shells:
    def __init__(self, crossing: Crossing, shelf: Shelf, pure: Collection[str]) -> None:
        self.prog = prog = shelf.prog
        self.shown = [shown_as(prog, crossing, t) for t in crossing.shown]
        held, places = shelf.objects(crossing, exported(prog)), dict[tuple[str, int | None], list[Shown]]()
        for s in self.shown:
            place = shelf.at(outermost(s.func.name)), s.file
            places.setdefault(place, []).append(s)
        self.rooms = [
            (at, Room(shelf, held, top_of(prog.files, file).module, pure), shown)
            for (at, file), shown in places.items()
        ]
        lacking = [(s, room.lacks(*names_wanted(s))) for _, room, shown in self.rooms for s in by_name(shown).values()]
        self.refused = [(s, name) for s, name in lacking if name]

    def source(self, funcs: list[Func], bodies: Mapping[str, Body], uses: ModuleUses) -> list[str]:
        if not self.shown:
            return []
        made = {f.name for f in funcs}
        rooms = ", ".join(kept_rows(room) for _, room, _ in self.rooms)
        lines = [f"static tt_py_room tt_py_rooms[{len(self.rooms)}] = {{{rooms}}};"]
        for k, (_, _, shown) in enumerate(self.rooms):
            for s in by_name(shown).values():
                body = bodies[s.func.name]
                if s.captures:
                    lines += called_inside(self.prog, s, body, uses)
                elif s.func.name not in made:
                    lines.append(wrapper(s.func, body, uses))
                lines.append(self.shell(s, k))
            lines += [line for s in shown for line in given_out(s, uses)]
        return lines

    def shell(self, s: Shown, room: int) -> str:
        source, name = c_string(shell_source(self.rooms[room][1], s))[0], shown_name(s.func.name)
        call = f'{{"{name}", {passed_as(entered_as(s))}, {BY_NAME}, NULL}}'
        return f"static tt_py_shell {shell_name(s)} = {{{source}, &tt_py_rooms[{room}], {call}, NULL, NULL}};"

    def room(self, k: int, at: str, room: Room) -> str:
        names, held = ", ".join(c_string(name)[0] for name in room.objects), ", ".join(room.objects.values())
        given = f"(const char *const[]){{{names}}}, (PyObject *const[]){{{held}}}" if names else "NULL, NULL"
        source = c_string(python_lines(room, room.lines))[0]
        return f"tt_py_room_made(&tt_py_rooms[{k}], {at}, {source}, {given}, {len(room.objects)})"

    def made(self, funcs: list[Func]) -> str:
        rooms = [self.room(k, at, room) for k, (at, room, _) in enumerate(self.rooms)]
        return "".join(f" || !{call}" for call in [*rooms, *self.shows(funcs, False)])

    def shows(self, funcs: list[Func], late: bool) -> list[str]:
        public = {f.name for f in funcs}
        return [
            f'tt_py_show_shell({at}, "{s.func.name}", {shown_function(s.closure)}({make_name(s.closure)}()))'
            for at, room, shown in self.rooms
            for s in by_name(shown).values()
            if s.func.name in public and bool(room.waits(names_wanted(s)[0])) is late
        ]

    def filled(self, home: str | None = None) -> list[str]:
        homes = {self.prog.bundle.homes.get(own) for _, room, _ in self.rooms for own in room.loaded.values()}
        filled = homes if home is None else homes & {home}
        return [f"tt_py_rooms_filled(tt_py_rooms, {len(self.rooms)})"] if filled else []


def check_shells(prog: Program, crossing: Crossing, errors: Diagnostics, pure: Collection[str]) -> None:
    for s, name in Shells(crossing, Shelf(prog, ""), pure).refused:
        message = (
            f"`{shown_name(s.func.name)}` is given to Python with its signature, which needs `{name}`, "
            "and only the module has that"
        )
        advice = help_only("name a public type or function there, or write the value itself in the signature")
        errors.record(error_at(s.func.node, Code.INVALID_EXPORT, message, advice))
