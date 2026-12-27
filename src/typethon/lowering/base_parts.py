import ast
from collections.abc import Iterator

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only, inside_library
from typethon.lowering.dataclass_init import POST_INIT
from typethon.lowering.inherit import builds_fields, super_call
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.declarations import decorated_by
from typethon.syntax.expressions import named
from typethon.syntax.walk import walk
from typethon.validate.class_shape import class_bases, initializer, linear_order, members
from typethon.validate.module import Module

Classes = dict[str, ast.ClassDef]
Read = tuple[str, ast.Attribute]
CLASS_NAMES = ("__name__", "__qualname__")


def definer(cls: ast.ClassDef, name: str, known: Classes) -> ast.ClassDef | None:
    return next((c for c in [cls, *linear_order(cls, known)] if name in members(c)), None)


def builder(cls: ast.ClassDef, known: Classes) -> ast.ClassDef | None:
    order = [cls, *linear_order(cls, known)]
    return next((c for c in order if c.decorator_list or initializer(c) is not None), None)


def started_base(cls: ast.ClassDef, known: Classes) -> ast.ClassDef | None:
    init = initializer(cls)
    if init is None:
        return None
    calls = (n for n in walk(init) if isinstance(n, ast.Attribute) and n.attr == "__init__" and super_call(n.value))
    if next(calls, None) is None:
        return None
    return next((known[b] for b in class_bases(cls) if b in known and builds_fields(b, known)), None)


def base_parts(cls: ast.ClassDef, known: Classes) -> Iterator[ast.ClassDef]:
    built = builder(cls, known)
    while built is not None:
        part = started_base(built, known)
        if part is not None:
            yield part
        built = None if part is None else builder(part, known)


def is_private(name: str) -> bool:
    return name.startswith("__") and not name.endswith("__")


def object_reads(method: ast.FunctionDef) -> list[Read]:
    if decorated_by(method, "staticmethod") or not method.args.args:
        return []
    receiver, found = method.args.args[0].arg, list[Read]()
    for node in walk(method):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            typed = isinstance(node.value, ast.Call) and called_name(node.value) == "type"
            held = sole_argument(node.value) if typed and isinstance(node.value, ast.Call) else node.value
            found += [(node.attr, node)] if named(held, (receiver,)) and not is_private(node.attr) else []
    return found


def reads_while_built(part: ast.ClassDef, known: Classes) -> list[Read]:
    built = builder(part, known)
    work = [POST_INIT if built is None or initializer(built) is None else "__init__"]
    seen, found = set[str](), list[Read]()
    while work:
        name = work.pop()
        owner = definer(part, name, known)
        if name not in seen and owner is not None:
            seen.add(name)
            reads = object_reads(members(owner)[name])
            found += reads
            work += [read for read, _ in reads]
    return found


def part_of_another(cls: ast.ClassDef, part: ast.ClassDef, read: Read, constant: bool, known: Classes) -> CompileError:
    name, node = read
    also = f"`{part.name}.__init__` also runs for the `{part.name}` part of a `{cls.name}`, where CPython"
    if name in CLASS_NAMES:
        message, advice = f"{also} gives `{cls.name}`", f"give the name to `{part.name}.__init__` as an argument"
        return error_at(node, Code.INVALID_CLASS_DEFINITION, message, help_only(advice))
    owner = definer(cls, name, known) or cls
    message = f"`{owner.name}` overrides `{name}`, but {also} {'reads' if constant else 'runs'} the override"
    advice = f"{'read' if constant else 'call'} `{name}` in a method other than `__init__`"
    return error_at(node, Code.INVALID_CLASS_DEFINITION, message, help_only(advice))


def reject_overridden_reads(module: Module, errors: Diagnostics) -> None:
    known, reported = {cls.name: cls for cls in module.classes}, set[ast.Attribute]()
    for cls in module.classes:
        with errors.within():
            for part in base_parts(cls, known):
                for name, node in reads_while_built(part, known):
                    owner = definer(part, name, known)
                    changed = name in CLASS_NAMES or (owner is not None and owner is not definer(cls, name, known))
                    if not changed or node in reported or inside_library(node):
                        continue
                    reported.add(node)
                    with errors.within():
                        raise part_of_another(cls, part, (name, node), name in module.attributes, known)
