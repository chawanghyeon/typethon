import ast
from functools import cached_property

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, Span, error_at, help_only, span_of
from typethon.middle.typed_keys import KEYED, METHODS, REFUSED_METHODS, TypedDecl, TypedKey
from typethon.middle.types import NONE, ClassT, DictT, Mode, OptT, Type, present, show
from typethon.models.typed_dicts import METHOD_NAMES, PICKED, display_call, key_in, known_key
from typethon.syntax.astutil import string_literal, tests_membership
from typethon.typeck.context import CheckContext, Narrowed

UNSEEN = "this use of the TypedDict `{name}` could not be rewritten; write it on a line of its own"
CLOSED = 'the keys of `{name}` are strings written in the code, as `m["{key}"]`, so each access names one field'
LOOP = "to visit every key, loop over `m.items()` where all the values share a type, or read each key by name"


class TypedCalls(CheckContext):
    @cached_property
    def typed_known(self) -> set[Span]:
        return set(self.module.modes.keyed)

    def typed_decl(self, t: Type | None) -> TypedDecl | None:
        found = present(t)
        return self.module.typed_dicts.get(found.name) if isinstance(found, ClassT) else None

    def learn_typed(self, e: ast.AST, decl: TypedDecl) -> None:
        span = span_of(e)
        if span in self.typed_known:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, UNSEEN.format(name=decl.name))
        self.module.modes.keyed[span] = decl.name
        self.errors.broken.add(self.current().node)

    def literal_key(self, part: ast.expr, at: ast.AST, decl: TypedDecl) -> TypedKey:
        text = string_literal(part)
        if text is None:
            example = decl.keys[0].name if decl.keys else "name"
            raise error_at(at, Code.INVALID_INDEX, CLOSED.format(name=decl.name, key=example), help_only(LOOP))
        return known_key(text, part, decl)

    def value_type(self, decl: TypedDecl, key: TypedKey) -> Type:
        held = self.classes[decl.name].fields[key.name]
        return held.inner if not key.required and isinstance(held, OptT) else held

    def typed_key(self, e: ast.Subscript, base: Type, decl: TypedDecl) -> Type:
        key = self.literal_key(e.slice, e, decl)
        if not isinstance(e.ctx, ast.Load):
            self.writable(e, decl, key)
        self.learn_typed(e, decl)
        object.__setattr__(e, "__class__", ast.Attribute)
        vars(e).update(attr=key.name)
        return self.stored_type(e, base)

    def writable(self, at: ast.AST, decl: TypedDecl, key: TypedKey) -> None:
        if key.readonly:
            raise error_at(at, Code.INVALID_ASSIGNMENT, f"the key `{key.name}` of `{decl.name}` is ReadOnly")

    def removable(self, at: ast.AST, decl: TypedDecl, key: TypedKey) -> None:
        self.writable(at, decl, key)
        if key.required:
            message = f"the key `{key.name}` of `{decl.name}` is required and cannot be removed"
            raise error_at(at, Code.INVALID_INDEX, message, help_only(f"write `NotRequired[...]` for `{key.name}`"))

    def typed_read(self, e: ast.Attribute, base: Type, t: Type) -> Type:
        decl = self.typed_decl(base)
        key = None if decl is None or KEYED not in vars(e) else decl.get(e.attr)
        if decl is None or key is None or key.required or not isinstance(e.ctx, ast.Load):
            return t
        if t != self.classes[decl.name].fields[key.name]:
            return t
        raise error_at(
            e,
            Code.INVALID_INDEX,
            f"the key `{key.name}` of `{decl.name}` may be missing, so reading it can fail",
            help_only(f'test `"{key.name}" in` the value first, or read it with `.get("{key.name}")`'),
        )

    def typed_delete(self, target: ast.Subscript, decl: TypedDecl) -> None:
        key = self.literal_key(target.slice, target, decl)
        self.removable(target, decl, key)
        self.learn_typed(target, decl)
        self.types[target] = self.value_type(decl, key)

    def typed_display(self, e: ast.Dict, expected: Type | None, use: Mode) -> Type | None:
        decl = self.typed_decl(expected)
        if decl is None:
            return None
        seen = self.display_keys(e, decl)
        missing = [k.name for k in decl.keys if k.required and k.name not in seen]
        if missing:
            message = f"`{decl.name}` needs the key `{missing[0]}`"
            raise error_at(e, Code.INVALID_ARGUMENTS, message, help_only(f'add `"{missing[0]}": ...` to the display'))
        self.learn_typed(e, decl)
        call = display_call(e, decl)
        object.__setattr__(e, "__class__", ast.Call)
        vars(e).update(func=call.func, args=call.args, keywords=call.keywords)
        return self.expr(e, expected, use)

    def display_keys(self, e: ast.Dict, decl: TypedDecl) -> set[str]:
        seen: set[str] = set()
        for k in e.keys:
            if k is None:
                message = f"a display of `{decl.name}` names each key, so `**` cannot spread into it"
                raise error_at(
                    e, Code.UNSUPPORTED_SYNTAX, message, help_only("copy with `m.copy()`, then set the keys")
                )
            key = self.literal_key(k, k, decl)
            if key.name in seen:
                raise error_at(k, Code.INVALID_INDEX, f"the key `{key.name}` is written twice")
            seen.add(key.name)
        return seen

    def typed_method(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
        decl = self.typed_decl(recv)
        if decl is None or f.attr not in METHODS:
            return None
        if f.attr in REFUSED_METHODS:
            message = f"`{f.attr}` {REFUSED_METHODS[f.attr]}, so `{decl.name}` has none"
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, help_only("set or remove each key by name"))
        if e.keywords or (f.attr in ("get", "pop") and not 1 <= len(e.args) <= 2):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{f.attr}` of `{decl.name}` takes a key written as a string")
        if f.attr == "update" and e.args and isinstance(e.args[0], ast.Dict):
            return self.typed_update(e, f, decl)
        self.typed_rename(e, f, decl)
        return None

    def typed_rename(self, e: ast.Call, f: ast.Attribute, decl: TypedDecl) -> None:
        name = f.attr
        if name in ("get", "pop"):
            key = self.literal_key(e.args[0], e, decl)
            if name == "pop":
                self.removable(e, decl, key)
            self.learn_typed(e, decl)
            f.attr = f"{PICKED[name, len(e.args) == 2]}{key.name}"
            e.args = e.args[1:]
        else:
            self.learn_typed(e, decl)
            f.attr = METHOD_NAMES[name]
        if f"{decl.name}.{f.attr}" not in self.funcs:
            message = f"`{name}` of `{decl.name}` would share or copy a value that is a list or an object"
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, help_only("read and set each key by name"))

    def typed_update(self, e: ast.Call, f: ast.Attribute, decl: TypedDecl) -> Type:
        display = e.args[0]
        assert isinstance(display, ast.Dict)
        for k in display.keys:
            if k is None:
                raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`update` takes a display that names each key")
            key = self.literal_key(k, k, decl)
            self.writable(k, decl, key)
        self.learn_typed(e, decl)
        return NONE

    def typed_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed] | None:
        if not tests_membership(test):
            return None
        owner = test.comparators[0]
        decl, path = self.typed_decl(self.types.get(owner)), self.path_key(owner)
        key = key_in(decl, test.left)
        if decl is None or key is None or key.required or path is None:
            return None
        found: Narrowed = {f"{path}.{key.name}": self.value_type(decl, key)}
        return (found, {}) if isinstance(test.ops[0], ast.In) else ({}, found)

    def typed_hint(self, got: Type, wanted: Type) -> Fix | None:
        if self.typed_decl(got) is None or not isinstance(present(wanted), DictT):
            return None
        advice = f"`{show(got)}` has fixed keys, which a `dict` does not; take `{show(got)}` as the parameter type"
        return help_only(advice)
