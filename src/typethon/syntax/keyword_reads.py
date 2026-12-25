import ast
import re
from dataclasses import dataclass
from itertools import pairwise
from keyword import iskeyword

from typethon.diagnostics.errors import Edit, Span
from typethon.syntax.calls import calls_within, steps_of
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.syntax.names import is_store
from typethon.syntax.rebinding import Position, end, mentions, start
from typethon.syntax.unconditional import STATEMENTS, reads_always
from typethon.syntax.walk import walk

Method = ast.FunctionDef | ast.AsyncFunctionDef
Passed = dict[str, bool]
TAKING, STORING = ("get", "pop"), ("setdefault", "set")
WHOLE = (ast.Constant, ast.Name, ast.Attribute, ast.Call, ast.Dict, ast.List)
OR = re.compile(r"\s*or\s*")


@dataclass(frozen=True)
class KeyRead:
    key: str
    how: str
    node: ast.Call | ast.Assign
    value: ast.expr | None
    held: ast.stmt
    after: ast.stmt


@dataclass(frozen=True)
class Written:
    edits: tuple[Edit, ...]
    handed: tuple[str, ...]
    defaults: dict[str, str]


def key_of(e: ast.expr) -> str | None:
    key = string_literal(e)
    return key if key is not None and key.isidentifier() and not iskeyword(key) else None


def taken_or_set(held: ast.stmt, call: ast.Call, name: str) -> str | None:
    func = call.func
    if not isinstance(func, ast.Attribute) or not named(func.value, (name,)):
        return None
    if call.keywords or any(isinstance(a, ast.Starred) for a in call.args):
        return None
    if func.attr == "setdefault":
        return func.attr if len(call.args) == 2 and isinstance(held, ast.Expr) and held.value is call else None
    always = isinstance(held, STATEMENTS) and reads_always(held, (start(call), end(call)))
    return func.attr if func.attr in TAKING and 1 <= len(call.args) <= 2 and always else None


def reads_in(held: ast.stmt, after: ast.stmt, name: str) -> list[KeyRead]:
    target = held.targets[0] if isinstance(held, ast.Assign) and len(held.targets) == 1 else None
    if isinstance(held, ast.Assign) and isinstance(target, ast.Subscript) and named(target.value, (name,)):
        key = key_of(target.slice)
        return [] if key is None else [KeyRead(key, "set", held, held.value, held, after)]
    found: list[KeyRead] = []
    for call in calls_within(held):
        how = taken_or_set(held, call, name)
        key = None if how is None else key_of(call.args[0])
        if how is not None and key is not None:
            found.append(KeyRead(key, how, call, call.args[1] if len(call.args) == 2 else None, held, after))
    return found


def key_reads(function: Method, name: str) -> list[KeyRead]:
    found = [read for held, after in pairwise(function.body) for read in reads_in(held, after, name)]
    nested = any(read.value is not None and mentions(read.value, name) for read in found)
    return found if not nested and len({read.key for read in found}) == len(found) else []


def handed_names(names: Passed, reads: list[KeyRead]) -> Passed:
    popped = {read.key for read in reads if read.how == "pop"}
    stored = {read.key: True for read in reads if read.how in STORING}
    return {name: always for name, always in names.items() if name not in popped} | stored


def text_of(source: str, e: ast.expr) -> str:
    text = ast.get_source_segment(source, e) or ""
    return text if isinstance(e, WHOLE) and "\n" not in text else f"({text})"


def between(lines: list[str], first: Position, last: Position) -> str:
    held = [line.encode() for line in lines[first[0] - 1 : last[0]]]
    held[-1] = held[-1][: last[1]]
    held[0] = held[0][first[1] :]
    return b"\n".join(held).decode()


def statement_out(lines: list[str], read: KeyRead) -> Edit | None:
    last = end(read.held)[0]
    alone = not between(lines, (read.held.lineno, 0), start(read.held)).strip() and read.after.lineno > last
    return Edit(Span(read.held.lineno, 0, last + 1, 0), "") if alone else None


def chosen_after(lines: list[str], read: KeyRead) -> Edit | None:
    for node in walk(read.held):
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or) and node.values[0] is read.node:
            first, last = start(node.values[0]), start(node.values[1])
            joined = OR.fullmatch(between(lines, end(node.values[0]), last))
            return Edit(Span(*first, *last), "") if joined else None
    return Edit(Span(*start(read.node), *end(read.node)), "None")


def left_out(lines: list[str], source: str, read: KeyRead) -> Edit | None:
    if read.how in STORING:
        assert read.value is not None
        if named(read.value, (read.key,)):
            return statement_out(lines, read)
        return Edit(Span(*start(read.held), *end(read.held)), f"{read.key} = {text_of(source, read.value)}")
    if read.value is None:
        return chosen_after(lines, read) if read.how == "get" else None
    if is_none(read.value):
        return chosen_after(lines, read)
    return Edit(Span(*start(read.node), *end(read.node)), text_of(source, read.value))


def kept_as_key(read: KeyRead) -> bool:
    held = read.held
    if isinstance(held, ast.AnnAssign):
        return held.value is read.node and named(held.target, (read.key,))
    return isinstance(held, ast.Assign) and held.value is read.node and all(named(t, (read.key,)) for t in held.targets)


def given_always(lines: list[str], read: KeyRead) -> Edit | None:
    if read.how == "set" or (read.value is not None and steps_of(read.value)):
        return None
    if read.how == "setdefault" or kept_as_key(read):
        return statement_out(lines, read)
    return Edit(Span(*start(read.node), *end(read.node)), read.key)


def declared(source: str, read: KeyRead, default: str) -> str:
    held = read.held
    typed = isinstance(held, ast.AnnAssign) and kept_as_key(read)
    text = ast.get_source_segment(source, held.annotation) if typed and isinstance(held, ast.AnnAssign) else None
    if text is None:
        return f"{read.key}={default}" if default else read.key
    return f"{read.key}: {text} = {default}" if default else f"{read.key}: {text}"


def constant_default(source: str, read: KeyRead) -> str | None:
    fixed = read.how == "pop" and isinstance(read.value, ast.Constant)
    return text_of(source, read.value) if fixed and read.value is not None else None


def names_apart(function: Method, read: KeyRead) -> bool:
    found = [n for s in function.body for n in mentions(s, read.key)]
    if read.how in STORING and read.value is not None and named(read.value, (read.key,)):
        return all(start(n) < start(read.held) or not is_store(n) for n in found)
    stored_later = any(is_store(n) and start(n) > end(read.held) for n in found)
    if read.how in STORING or (read.how == "get" and stored_later):
        return not found
    outer = any(isinstance(n, ast.Global | ast.Nonlocal) and read.key in n.names for n in walk(function))
    bound = not found or any(map(is_store, found))
    return not outer and bound and all(start(n) >= start(read.held) for n in found)


def written_reads(source: str, lines: list[str], reads: list[KeyRead], names: Passed) -> Written | None:
    edits: list[Edit] = []
    defaults: dict[str, str] = {}
    for read in reads:
        always = names.get(read.key)
        if always is None:
            edit = left_out(lines, source, read)
        else:
            default = "" if always else constant_default(source, read)
            edit = None if default is None else given_always(lines, read)
            if default is not None and read.how == "pop":
                defaults[read.key] = declared(source, read, default)
        if edit is None:
            return None
        edits.append(edit)
    return Written(tuple(edits), tuple(handed_names(names, reads)), defaults)
