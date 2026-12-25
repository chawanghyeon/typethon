import ast
import re

from typethon.diagnostics.errors import Applicability, Edit, Fix, Span
from typethon.syntax.declarations import decorated_by, functions_by_name
from typethon.syntax.expressions import named
from typethon.syntax.rebinding import Position, end, mentions, outside_texts, path_to, start
from typethon.syntax.scopes import parameters_named
from typethon.syntax.walk import parents_in, walk

SEPARATOR = re.compile(r"[ \t]*,?[ \t]*")
OWN_CLASS = ("super", "__class__")
Method = ast.FunctionDef | ast.AsyncFunctionDef


def methods_called(node: ast.AST, receiver: str, methods: dict[str, Method], reads: bool) -> set[str] | None:
    parents, found = parents_in(node), set[str]()
    for name in mentions(node, receiver):
        read = parents.get(name)
        if not isinstance(read, ast.Attribute):
            return None
        call = parents.get(read)
        if read.attr in methods and isinstance(call, ast.Call) and call.func is read:
            found.add(read.attr)
        elif read.attr in methods or not reads:
            return None
    return found


def receiver_of(method: Method) -> str | None:
    args = method.args
    if method.decorator_list or method.name.startswith("__") or args.posonlyargs or not args.args:
        return None
    name = args.args[0].arg
    again = parameters_named(method, name)
    read = {n for n in outside_texts(method) if named(n, (name,))}
    special = any(named(n, OWN_CLASS) for n in walk(method))
    return name if len(again) == 1 and len(read) == len(mentions(method, name)) and not special else None


def reached(called: set[str], methods: dict[str, Method]) -> dict[str, str] | None:
    found: dict[str, str] = {}
    left = sorted(called)
    while left:
        name = left.pop()
        method = methods[name]
        if name in found or decorated_by(method, "staticmethod"):
            continue
        receiver = receiver_of(method)
        inner = None if receiver is None else methods_called(method, receiver, methods, False)
        if receiver is None or inner is None:
            return None
        found[name] = receiver
        left += sorted(inner)
    return found


def named_elsewhere(tree: ast.Module, cls: ast.ClassDef, names: set[str]) -> bool:
    heirs = [n for n in walk(tree) if isinstance(n, ast.ClassDef) and n is not cls and n.bases]
    overridden = any(names & functions_by_name(heir.body).keys() for heir in heirs)
    read = [n for n in walk(tree) if isinstance(n, ast.Attribute) and n.attr in names]
    return overridden or any(not isinstance(n.value, ast.Name) or n.value.id == cls.name for n in read)


def freed(method: Method, receiver: str, owner: str, lines: list[str], file: int | None) -> list[Edit]:
    line, col = method.lineno, method.col_offset
    first = method.args.args[0]
    last, stop = first.end_lineno or first.lineno, first.end_col_offset or first.col_offset
    rest = lines[last - 1].encode()[stop:].decode()
    after = SEPARATOR.match(rest)
    stop += after.end() if after is not None else 0
    marked = Edit(Span(line, 0, line, 0, file), f"{lines[line - 1][:col]}@staticmethod\n")
    taken = Edit(Span(*start(first), last, stop, file), "")
    calls = [Edit(Span(*start(n), *end(n), file), owner) for n in mentions(method, receiver)]
    return [marked, taken, *calls]


def without_object(source: str, place: Position, file: int | None) -> Fix | None:
    tree = ast.parse(source)
    path = [step.stmt for step in path_to(tree, place)][:3]
    if len(path) < 3 or not isinstance(path[0], ast.ClassDef) or not isinstance(path[1], ast.FunctionDef):
        return None
    cls, init, stmt = path[0], path[1], path[2]
    methods = functions_by_name(cls.body)
    if cls.bases or not init.args.args:
        return None
    called = methods_called(stmt, init.args.args[0].arg, methods, True)
    found = None if called is None else reached(called, methods)
    if not found or named_elsewhere(tree, cls, {*found}):
        return None
    lines = source.split("\n")
    edits = [edit for name in found for edit in freed(methods[name], found[name], cls.name, lines, file)]
    shown = ", ".join(f"`{name}`" for name in sorted(found))
    message = f"write `@staticmethod` on {shown}, which reads nothing of the object"
    return Fix(message, Applicability.UNSAFE, tuple(edits))
