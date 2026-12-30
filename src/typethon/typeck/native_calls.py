import ast
from collections.abc import Callable, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, InternalError, error_at, help_only
from typethon.lowering.builtin_lowering import NATIVES as CORE
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import ANY_METHOD
from typethon.middle.limits import Limit
from typethon.middle.natives import COPIED, COUNTED, PREFIX, UNPACKED, lookup
from typethon.middle.program import DerivedFn, Func, Inline, Once
from typethon.middle.special import ancestry, generated_from_fields, nearest_dataclass
from typethon.middle.types import (
    BOOL,
    INT,
    JSONV,
    TEXTS,
    ClassT,
    FnT,
    Mode,
    OpaqueT,
    ParamT,
    PythonTwin,
    Type,
    of_any_length,
    parts_of,
    sequenced,
    show,
)
from typethon.syntax.calls import calls_hidden
from typethon.syntax.expressions import access_path, dotted_name, int_literal
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import names_module
from typethon.typeck.annotations import resolve, written_type, wrong_count
from typethon.typeck.any_conversions import freeze, json_objects, kept_alone, result_of
from typethon.typeck.arguments import (
    arity,
    bind_arguments,
    bound_keywords,
    extern,
    read_again,
    rewritten_call,
    typed_argument,
    typed_arguments,
)
from typethon.typeck.awaits import spawned, waited
from typethon.typeck.builtin_calls import typed_builtin
from typethon.typeck.distinct import named_here, read_as_base
from typethon.typeck.enum_calls import held_value
from typethon.typeck.iteration import in_a_list, listed_over, loopable
from typethon.typeck.library_objects import held_by_library
from typethon.typeck.lineage import of_library_class
from typethon.typeck.method_calls import base_type, receive
from typethon.typeck.narrowing import any_held
from typethon.typeck.places import is_variable_place, reads_of
from typethon.typeck.state import FnCtxt
from typethon.validate.imports import unknown_member
from typethon.validate.syntax import missing_module


class LibrarySite:
    def __init__(self, cx: FnCtxt) -> None:
        self.cx, self.arguments, self.bindings, self.types = cx, cx.arguments, cx.bindings, cx.types

    @property
    def executable(self) -> bool:
        return self.cx.module.executable

    def bind(self, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None:
        bind_arguments(self.cx, e, params, what)

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        read_as_base(self.cx, [e])
        self.cx.mixed.add(e)
        return self.cx.enter.expr(self.cx, e, expected, use)

    def typed_argument(self, a: ast.expr, t: Type | None, mode: Mode, i: int, what: str) -> Type:
        read_as_base(self.cx, [a])
        return typed_argument(self.cx, a, (t, mode), i, what)

    def rounded(self, e: ast.Call, name: str) -> Type:
        self.intrinsic(e, name)
        return typed_builtin(self.cx, e, name)

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
        read_as_base(self.cx, self.arguments.get(e, e.args))
        return typed_arguments(self.cx, e, expected, what)

    def arity(self, e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None:
        arity(e, given, count, what)

    def keyword_values(
        self, e: ast.Call, names: list[str], what: str, positional: int | None = None
    ) -> dict[str, ast.expr]:
        return bound_keywords(e, names, what, positional)

    def lend_receiver(self, e: ast.Call) -> None:
        assert isinstance(e.func, ast.Attribute)
        receive(self.cx, e.func.value, self.types[e.func.value], Mode.READ)

    def base_type(self, base: ast.expr) -> Type:
        return base_type(self.cx, base)

    def read_twice(self, e: ast.expr) -> ast.expr:
        return self.bindings.copied(e)

    def is_place(self, e: ast.expr) -> bool:
        return is_variable_place(self.cx, e)

    def local(self, name: str) -> bool:
        return name in self.cx.current().vars

    def template(self, e: ast.Call, c: str, limits: tuple[Limit | None, ...] = ()) -> None:
        self.cx.calls[e] = Inline(c, limits)

    def derive(
        self, e: ast.Call, name: str, *given: int, types: tuple[Type, ...] = (), words: tuple[str, ...] = ()
    ) -> None:
        derived = self.cx.libraries.derived[name]
        self.cx.calls[e] = DerivedFn(name, given, types, derived.runs, words, derived.reaches)

    def cross(self, t: Type, node: ast.expr) -> None:
        self.cx.crossed.setdefault(t, node)

    def intrinsic(self, e: ast.Call, name: str) -> None:
        self.cx.calls[e] = Intrinsic(name)

    def spawned(self, e: ast.Call, what: str, takes_tasks: bool = False) -> list[Type]:
        return spawned(self.cx, e, what, takes_tasks)

    def waited(self, operand: ast.expr, what: str) -> Type:
        return waited(self.cx, operand, what)

    def call_instead(self, e: ast.Call, name: str, args: list[ast.expr], keywords: list[ast.keyword]) -> Type:
        e.func, e.args, e.keywords = loaded(name, e.func), args, keywords
        return native_call(self.cx, e, None) if calls_hidden(e, PREFIX) else self.cx.enter.call(self.cx, e)

    def rewritten_call(self, e: ast.expr, call: ast.expr) -> Type:
        return rewritten_call(self.cx, e, call)

    def held_by_library(self, e: ast.expr) -> ast.expr:
        return held_by_library(self.cx, e)

    def listed_over(self, source: ast.expr, t: Type, name: str) -> ast.ListComp:
        return listed_over(self.cx, source, t, name)

    def freeze(self, e: ast.expr) -> None:
        freeze(self.cx, e)

    def written_type(self, text: str, at: ast.expr) -> Type:
        return written_type(self.cx, text, at)

    def result_of(self, name: str, at: ast.expr) -> Type:
        return result_of(self.cx, name, at)

    def json_objects(self, t: Type) -> bool:
        return json_objects(self.cx, t)

    def alone(self, t: Type) -> bool:
        return kept_alone(self.cx, t)

    def annotation(self, e: ast.expr) -> Type:
        return resolve(self.cx, e)

    def is_function(self, name: str) -> bool:
        return name in self.cx.funcs

    def is_lent_function(self, name: str) -> bool:
        found = self.cx.current().vars.get(name)
        return found is not None and isinstance(found.type, FnT)

    def twin_of(self, e: ast.Name) -> PythonTwin | None:
        cx = self.cx
        if self.local(e.id):
            return None
        kind = cx.libraries.distinct_named(e.id) if e.id in cx.new_types else None
        held = cx.libraries.scoped_type(e.id, cx.module.brought) or cx.libraries.types.get(e.id)
        return kind.twin if kind is not None else None if held is None or held.rules.open else held.rules.twin

    def named_class(self, e: ast.expr) -> str | None:
        return e.id if isinstance(e, ast.Name) and e.id in self.cx.classes and not self.local(e.id) else None

    def names_type(self, e: ast.Name) -> bool:
        cx = self.cx
        return any(e.id in table for table in (cx.classes, cx.record_nodes, cx.enums)) and not self.local(e.id)

    def names_exception(self, e: ast.Name) -> bool:
        return e.id in self.cx.exceptions and not self.local(e.id)

    def is_dataclass(self, name: str) -> bool:
        held = [self.cx.classes[c] for c in ancestry(self.cx.classes, name)] if name in self.cx.classes else []
        return any(c.dataclass and not c.typed for c in held)

    def dataclass_fields(self, name: str) -> Mapping[str, Type] | None:
        found = self.cx.classes.get(name)
        return found.fields if found is not None and found.dataclass else None

    def maker(self, name: str) -> str | None:
        return self.cx.module.makers.get(name)

    def read_again(self, place: ast.expr) -> ast.expr:
        return read_again(self.cx, place)

    def reads_of(self, e: ast.expr, times: int) -> list[ast.expr]:
        return reads_of(self.cx, e, times)

    def work_out_once(self, e: ast.Call, place: ast.expr, again: list[ast.expr]) -> None:
        if any(part in self.cx.rewrites or isinstance(part, ast.Subscript) for part in access_path(place)):
            self.cx.once[e] = Once([(place, *again)])

    def shown_fields(self, name: str) -> tuple[str, ...] | None:
        found = self.cx.classes.get(name)
        if found is None or found.thrown or not generated_from_fields(self.cx.funcs, name, "repr"):
            return None
        found = nearest_dataclass(self.cx.classes, name)
        return None if found is None else tuple(f for f in found.fields if f not in found.unshown)

    def is_typed_dict(self, name: str) -> bool:
        return name in self.cx.classes and self.cx.classes[name].typed

    def subclasses(self, name: str) -> tuple[str, ...]:
        return tuple(c.name for c in self.cx.classes.values() if c.base == name)

    def for_each_held(self, base: str, e: ast.expr, check: Callable[[str], None]) -> None:
        self.cx.held_checks[(base, e)] = check

    def library_class(self, name: str) -> str:
        made = self.cx.instances.get(name)
        return "" if made is None else self.cx.errors.shown.get(made.template, "")

    def enum_mixin(self, name: str) -> str:
        return self.cx.enums[name].mixin


def native_call(cx: FnCtxt, e: ast.Call, expected: Type | None) -> Type:
    assert isinstance(e.func, ast.Name)
    own = OWN_CALLS.get(e.func.id)
    if own is not None:
        return own(cx, e)
    rewritten = cx.libraries.functions.get(e.func.id)
    if rewritten is not None:
        return rewritten(LibrarySite(cx), e, expected)
    name = e.func.id.removeprefix(PREFIX)
    derived = cx.libraries.derived.get(name)
    if derived is not None and derived.check is not None:
        return derived.check(LibrarySite(cx), e, expected)
    natives = CORE if name in CORE else cx.libraries.natives
    overloads = natives.get(name)
    if overloads is None:
        raise InternalError(f"the compiler wrote a call of `{name}`, which no native function stands for")
    types = typed_arguments(cx, e, [(None, Mode.READ)] * len(overloads[0].params), name)
    if any(isinstance(t, ParamT) for t in types):
        return overloads[0].result
    found = lookup(natives, name, types)
    if found is None:
        given = cx.arguments.get(e, e.args)
        types = [held_value(cx, a, t) for a, t in zip(given, types, strict=True)]
        found = lookup(natives, name, types)
    if found is None:
        shown = ", ".join(show(t) for t in types)
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"this function of the standard library does not take ({shown})")
    return named_here(cx, extern(cx, e, found))


def counted_parts(cx: FnCtxt, e: ast.Call) -> Type:
    t, _ = typed_arguments(cx, e, [(None, Mode.READ), (INT, Mode.READ)], "counted")
    wanted = int_literal(e.args[1])
    if sequenced(t) and len(parts_of(t)) != wanted:
        raise wrong_count(e, t, wanted or 0)
    if not sequenced(t) and not of_any_length(t):
        raise error_at(e, Code.INVALID_ASSIGNMENT, f"cannot unpack {show(t)}")
    cx.calls[e] = Intrinsic.COUNTED
    return BOOL


def by_position(cx: FnCtxt, t: Type) -> bool:
    if isinstance(t, ClassT):
        return t == JSONV or (t.name in cx.classes and of_library_class(cx, t.name))
    return of_any_length(t) or sequenced(t) or t in TEXTS


def counted_items(cx: FnCtxt, e: ast.Call) -> Type:
    source = e.args[0]
    t = base_type(cx, held_by_library(cx, source))
    if loopable(cx, t) and not by_position(cx, t):
        raise error_at(source, Code.INVALID_ASSIGNMENT, f"cannot unpack {show(t)}", in_a_list(source, t))
    return typed_builtin(cx, e, "len")


def copied_value(cx: FnCtxt, e: ast.Call) -> Type:
    shape = None if any_held(cx, e.args[0]) is None else JSONV
    [t] = typed_arguments(cx, e, [(shape, Mode.READ)], "copy")
    cx.calls[e] = Intrinsic.COPY
    return t


OWN_CALLS: dict[str, Callable[[FnCtxt, ast.Call], Type]] = {
    COPIED: copied_value,
    COUNTED: counted_parts,
    UNPACKED: counted_items,
}


def names_variable(cx: FnCtxt, f: ast.Attribute) -> bool:
    root = access_path(f)[0]
    name = cx.bindings.key(root) if isinstance(root, ast.Name) else ""
    return name in cx.current().vars or name in cx.partial or name in cx.poisoned


def names_other(cx: FnCtxt, f: ast.Attribute, root: str) -> bool:
    if names_module(access_path(f)[0]):
        return False
    known = (cx.classes, cx.funcs, cx.enums, cx.module.constants, cx.module.brought)
    return any(root in names for names in known) or names_variable(cx, f)


def module_path(cx: FnCtxt, f: ast.Attribute) -> str | None:
    path = dotted_name(f)
    root = "" if path is None else path.partition(".")[0]
    return None if root not in cx.libraries.whole or names_other(cx, f, root) else path


def module_value(cx: FnCtxt, e: ast.expr) -> None:
    path = module_path(cx, e) if isinstance(e, ast.Attribute) else None
    if path is None or path.partition(".")[0] not in cx.module.imported:
        return
    module, _, name = path.rpartition(".")
    if path in cx.libraries.refused:
        raise refused_member(cx, e, path)
    if name in cx.libraries.provided.get(module, ()):
        held = path in cx.libraries.provided
        advice = None if held else help_only(f"call it, or pass a lambda that calls it, as `lambda x: {path}(x)`")
        raise error_at(e, Code.LENT_FUNCTION, f"`{path}` is not a value a name can hold", advice)
    raise error_at(e, Code.UNRESOLVED_REFERENCE, unknown_member(path, cx.libraries))


def refused_member(cx: FnCtxt, e: ast.expr, path: str) -> CompileError:
    held = path if path in cx.libraries.refused else path.rpartition(".")[0]
    why = cx.libraries.refused.get(held)
    message = f"`{held}` is not supported here: {why.reason}" if why else unknown_member(path, cx.libraries)
    return error_at(e, Code.UNRESOLVED_IMPORT, message, help_only(why.advice) if why and why.advice else None)


def module_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, path: str) -> Type:
    if path.partition(".")[0] not in cx.module.imported:
        raise missing_module(f, path)
    known = cx.libraries.functions.get(path)
    if known is not None:
        return known(LibrarySite(cx), e, cx.hints.get(e))
    derived, count = cx.libraries.derived, len(e.args) + len(e.keywords)
    found = derived.get(f"{path}/{count}") or derived.get(path)
    if found is None or found.check is None:
        raise refused_member(cx, f, path)
    return found.check(LibrarySite(cx), e, cx.hints.get(e))


def library_call(cx: FnCtxt, e: ast.Call, name: str) -> Type | None:
    check = cx.libraries.functions.get(cx.libraries.named(name, cx.module.brought))
    return None if check is None else check(LibrarySite(cx), e, None)


def library_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type | None:
    if not isinstance(f.value, ast.Name) or f.value.id in cx.current().vars or names_module(f.value):
        return None
    owner = cx.libraries.named(f.value.id, cx.module.brought)
    given = cx.libraries.classes.get(owner)
    if given is None:
        return None
    if f.attr not in given:
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"typethon has no `{owner}.{f.attr}`")
    return given[f.attr](LibrarySite(cx), e, None)


def library_method(cx: FnCtxt, e: ast.Call, name: str, recv: Type, callee: Func | None) -> Type | None:
    known = f"{recv.name}.{name}" if isinstance(recv, OpaqueT) else callee.name if callee is not None else ""
    others = f"{recv.name}.{ANY_METHOD}" if isinstance(recv, OpaqueT) else ""
    check = cx.libraries.methods.get(known) or cx.libraries.methods.get(others)
    return None if check is None else check(LibrarySite(cx), e, cx.hints.get(e))


def prepare_arguments(cx: FnCtxt, e: ast.Call, callee: Func) -> None:
    prepare = cx.libraries.prepare.get(callee.name)
    if prepare is not None:
        prepare(e)
