import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, error_at, help_only
from typethon.expand.typed_dicts import METHOD_NAMES, PICKED, display_call, key_in, known_key, setter_name
from typethon.middle.typed_keys import KEYED, METHODS, REFUSED_METHODS, TypedDecl, TypedKey
from typethon.middle.types import JSONV, DictT, Mode, OptT, Type, present, show
from typethon.syntax.astutil import write_as
from typethon.syntax.expressions import string_literal, tests_membership
from typethon.syntax.new_nodes import is_present, part_of
from typethon.syntax.walk import copied
from typethon.typeck.lineage import typed_decl
from typethon.typeck.narrowing import path_key
from typethon.typeck.state import FnCtxt, Narrowed

CLOSED = 'the keys of `{name}` are strings written in the code, as `m["{key}"]`, so each access names one field'
LOOP = "to visit every key, loop over `m.items()` where all the values share a type, or read each key by name"


def literal_key(part: ast.expr, at: ast.AST, decl: TypedDecl) -> TypedKey:
    text = string_literal(part)
    if text is None:
        example = decl.keys[0].name if decl.keys else "name"
        raise error_at(at, Code.INVALID_INDEX, CLOSED.format(name=decl.name, key=example), help_only(LOOP))
    return known_key(text, part, decl)


def value_type(cx: FnCtxt, decl: TypedDecl, key: TypedKey) -> Type:
    held = cx.classes[decl.name].fields[key.name]
    return held.inner if not key.required and isinstance(held, OptT) else held


def typed_key(e: ast.Subscript, decl: TypedDecl) -> None:
    key = literal_key(e.slice, e, decl)
    if not isinstance(e.ctx, ast.Load):
        writable(e, decl, key)
        refuse_optional(e, key)
    typed_field(e, key)


def typed_field(e: ast.Subscript, key: TypedKey) -> None:
    write_as(e, copied(e))
    object.__setattr__(e, "__class__", ast.Attribute)
    vars(e).update({"attr": key.name, KEYED: True})


def refuse_optional(at: ast.AST, key: TypedKey) -> None:
    if not key.required:
        message = f"the key `{key.name}` may be missing, so it is set or removed by a statement of its own"
        raise error_at(at, Code.UNSUPPORTED_SYNTAX, message)


def writable(at: ast.AST, decl: TypedDecl, key: TypedKey) -> None:
    if key.readonly:
        raise error_at(at, Code.INVALID_ASSIGNMENT, f"the key `{key.name}` of `{decl.name}` is ReadOnly")


def removable(at: ast.AST, decl: TypedDecl, key: TypedKey) -> None:
    writable(at, decl, key)
    if key.required:
        message = f"the key `{key.name}` of `{decl.name}` is required and cannot be removed"
        raise error_at(at, Code.INVALID_INDEX, message, help_only(f"write `NotRequired[...]` for `{key.name}`"))


def typed_read(cx: FnCtxt, e: ast.Attribute, base: Type, t: Type) -> Type:
    decl = typed_decl(cx, base)
    key = None if decl is None or KEYED not in vars(e) else decl.get(e.attr)
    if decl is None or key is None or key.required or not isinstance(e.ctx, ast.Load):
        return t
    if t != cx.classes[decl.name].fields[key.name]:
        return t
    raise error_at(
        e,
        Code.INVALID_INDEX,
        f"the key `{key.name}` of `{decl.name}` may be missing, so reading it can fail",
        help_only(f'test `"{key.name}" in` the value first, or read it with `.get("{key.name}")`'),
    )


def typed_display(cx: FnCtxt, e: ast.Dict, expected: Type | None, use: Mode) -> Type | None:
    decl = typed_decl(cx, expected)
    if decl is None:
        return None
    seen = display_keys(e, decl)
    missing = [k.name for k in decl.keys if k.required and k.name not in seen]
    if missing:
        message = f"`{decl.name}` needs the key `{missing[0]}`"
        raise error_at(e, Code.INVALID_ARGUMENTS, message, help_only(f'add `"{missing[0]}": ...` to the display'))
    call = display_call(e, decl)
    object.__setattr__(e, "__class__", ast.Call)
    vars(e).update(func=call.func, args=call.args, keywords=call.keywords)
    return cx.enter.expr(cx, e, expected, use)


def display_keys(e: ast.Dict, decl: TypedDecl) -> set[str]:
    seen: set[str] = set()
    for k in e.keys:
        if k is None:
            message = f"a display of `{decl.name}` names each key, so `**` cannot spread into it"
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, message, help_only("copy with `m.copy()`, then set the keys"))
        key = literal_key(k, k, decl)
        if key.name in seen:
            raise error_at(k, Code.INVALID_INDEX, f"the key `{key.name}` is written twice")
        seen.add(key.name)
    return seen


def typed_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    decl = typed_decl(cx, recv)
    if decl is None or f.attr not in METHODS:
        return None
    if f.attr in REFUSED_METHODS:
        message = f"`{f.attr}` {REFUSED_METHODS[f.attr]}, so `{decl.name}` has none"
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, help_only("set or remove each key by name"))
    if e.keywords or (f.attr in ("get", "pop") and not 1 <= len(e.args) <= 2):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{f.attr}` of `{decl.name}` takes a key written as a string")
    if f.attr == "update" and e.args and isinstance(e.args[0], ast.Dict):
        typed_update(e, f, e.args[0], decl)
        return None
    typed_rename(cx, e, f, decl)
    return None


def typed_rename(cx: FnCtxt, e: ast.Call, f: ast.Attribute, decl: TypedDecl) -> None:
    name = f.attr
    if name in ("get", "pop"):
        key = literal_key(e.args[0], e, decl)
        if name == "pop":
            removable(e, decl, key)
        f.attr = f"{PICKED[name, len(e.args) == 2]}{key.name}"
        e.args = e.args[1:]
    else:
        f.attr = METHOD_NAMES[name]
    if f"{decl.name}.{f.attr}" not in cx.funcs:
        message = f"`{name}` of `{decl.name}` would share or copy a value that is a list or an object"
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, help_only("read and set each key by name"))


def typed_update(e: ast.Call, f: ast.Attribute, display: ast.Dict, decl: TypedDecl) -> None:
    keys: list[TypedKey] = []
    for k in display.keys:
        if k is None:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`update` takes a display that names each key")
        keys.append(literal_key(k, k, decl))
        writable(k, decl, keys[-1])
    f.attr = setter_name(keys)
    e.args = display.values


def typed_narrowing(cx: FnCtxt, test: ast.expr) -> tuple[Narrowed, Narrowed] | None:
    if not tests_membership(test):
        return None
    owner = test.comparators[0]
    decl, path = typed_decl(cx, cx.types.get(owner)), path_key(cx, owner)
    key = key_in(decl, test.left)
    if decl is None or key is None or key.required or path is None:
        return None
    found: Narrowed = {f"{path}.{key.name}": value_type(cx, decl, key)}
    return (found, {}) if isinstance(test.ops[0], ast.In) else ({}, found)


def asks_key(cx: FnCtxt, test: ast.Compare, owner: Type) -> bool:
    decl = typed_decl(cx, owner)
    key = key_in(decl, test.left)
    if decl is None or key is None or key.required or value_type(cx, decl, key) == JSONV:
        return False
    write_as(test, copied(test))
    found = is_present(part_of(test.comparators[0], key.name, test.left), test)
    held = [ast.IsNot() if isinstance(test.ops[0], ast.In) else ast.Is()]
    assert isinstance(found, ast.Compare)
    vars(test).update(left=found.left, ops=held, comparators=found.comparators)
    return True


def typed_hint(cx: FnCtxt, got: Type, wanted: Type) -> Fix | None:
    if typed_decl(cx, got) is None or not isinstance(present(wanted), DictT):
        return None
    advice = f"`{show(got)}` has fixed keys, which a `dict` does not; take `{show(got)}` as the parameter type"
    return help_only(advice)
