import ast
import builtins
from enum import StrEnum

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.python_packages.objects import FUTURE, NAME, OBJECT
from typethon.middle.library import CallCheck, Site
from typethon.middle.natives import PREFIX
from typethon.middle.program import FunctionValue
from typethon.middle.types import (
    BOOL,
    NONE,
    ClassT,
    CoroT,
    IterT,
    Mode,
    NamedT,
    OpaqueT,
    ParamT,
    Type,
    components,
    immutable,
)
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import dict_entries
from typethon.syntax.imports import Imported
from typethon.syntax.new_nodes import called, constants_at

LONGEST = 80


class Given(StrEnum):
    READ = "r"
    OWNED = "o"
    NOTHING = "n"


def loading(i: Imported) -> ast.expr:
    if not i.whole:
        return called(f"{PREFIX}{NAME}_member", constants_at([i.module, i.name], i.statement), i.statement)
    kind = "module" if i.aliased else "root"
    return called(f"{PREFIX}{NAME}_{kind}", constants_at([i.module], i.statement), i.statement)


def shown_call(e: ast.expr) -> str:
    text = " ".join(source_text(e).split())
    return text if len(text) <= LONGEST else f"{text[: LONGEST - 3]}..."


def word(e: ast.expr) -> str:
    assert isinstance(e, ast.Constant) and isinstance(e.value, str)
    return e.value


def has_object(t: Type) -> bool:
    return t == OBJECT or any(map(has_object, components(t)))


def is_open(t: Type) -> bool:
    return isinstance(t, ParamT) or any(map(is_open, components(t)))


def result_type(site: Site, e: ast.Call, expected: Type | None) -> Type:
    if expected is None or has_object(expected) or is_open(expected):
        return OBJECT
    if expected != NONE:
        site.cross(expected, e)
    return expected


def names_builtin(site: Site, a: ast.expr) -> bool:
    if not isinstance(a, ast.Name) or not callable(getattr(builtins, a.id, None)):
        return False
    return not (site.local(a.id) or site.is_function(a.id) or site.names_type(a) or site.names_exception(a))


def as_object(site: Site, a: ast.expr) -> ast.expr:
    if isinstance(a, ast.Name) and site.names_exception(a):
        return called(f"{PREFIX}{NAME}_error", constants_at([a.id], a), a)
    if isinstance(a, ast.Name) and site.names_type(a):
        return called(f"{PREFIX}{NAME}_class", [a], a)
    if isinstance(a, ast.Name) and (twin := site.twin_of(a)) is not None:
        return called(f"{PREFIX}{NAME}_member", constants_at([twin.module, twin.name], a), a)
    if isinstance(a, ast.Name) and names_builtin(site, a):
        return called(f"{PREFIX}{NAME}_member", constants_at(["builtins", a.id], a), a)
    if isinstance(a, ast.Attribute) and names_builtin(site, a.value):
        return called(f"{PREFIX}{NAME}_attribute", [*constants_at([a.attr], a), as_object(site, a.value)], a)
    return in_place(a)


def class_given(site: Site, e: ast.Call, expected: Type | None) -> Type:
    held = site.annotation(e.args[0])
    if not isinstance(held, ClassT | NamedT):
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"a Python package cannot be given `{source_text(e)}`")
    site.cross(held, e)
    site.arguments[e] = []
    site.derive(e, f"{NAME}_class", types=(held,))
    return OBJECT


def error_given(site: Site, e: ast.Call, expected: Type | None) -> Type:
    name = word(e.args[0])
    site.arguments[e] = []
    site.derive(e, f"{NAME}_error", words=(name,))
    return OBJECT


def in_place(a: ast.expr) -> ast.expr:
    if isinstance(a, ast.Slice):
        ends = [placed(ast.Constant(None), a) if end is None else end for end in (a.lower, a.upper, a.step)]
        return called(f"{PREFIX}{NAME}_slice", ends, a)
    if isinstance(a, ast.List | ast.Tuple | ast.Set) and not any(isinstance(x, ast.Starred) for x in a.elts):
        return called(f"{PREFIX}{NAME}_{type(a).__name__.lower()}", a.elts, a)
    if isinstance(a, ast.Dict) and None not in a.keys:
        return called(f"{PREFIX}{NAME}_dict", dict_entries(a), a)
    return a


def unpacked(a: ast.expr) -> CompileError:
    return error_at(
        a,
        Code.UNSUPPORTED_SYNTAX,
        "a call of a Python package takes no `*` or `**` argument yet",
        help_only("write the arguments out, or call it in a Python file"),
    )


def handed(site: Site, a: ast.expr, i: int) -> Given:
    if isinstance(a, ast.Constant) and a.value is None:
        return Given.NOTHING
    if isinstance(a, ast.Starred):
        raise unpacked(a)
    if isinstance(a, FunctionValue):
        a.handed = True
    lent = isinstance(a, ast.Name) and site.is_lent_function(a.id)
    t = site.typed_argument(a, None, Mode.OWN if lent else Mode.READ, i, "a call of a Python package")
    if t == OBJECT:
        return Given.READ
    if t == NONE:
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, "this call returns None and has no value to pass")
    if has_object(t) or isinstance(t, IterT | CoroT) or (isinstance(t, OpaqueT) and t.rules.twin is None):
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"a Python package cannot be given {source_text(a)}")
    site.cross(t, a)
    if immutable(t):
        return Given.READ
    site.typed_argument(a, None, Mode.OWN, i, "a call of a Python package")
    return Given.OWNED


def hand_over(site: Site, e: ast.Call, values: list[ast.expr]) -> str:
    values = [as_object(site, a) for a in values]
    kinds = [handed(site, a, i) for i, a in enumerate(values)]
    site.arguments[e] = [a for a, kind in zip(values, kinds, strict=True) if kind is not Given.NOTHING]
    return "".join(kinds)


def caught(site: Site, e: ast.Call, expected: Type | None) -> Type:
    half = len(e.args) // 2
    site.arguments[e] = e.args[half:]
    for i, root in enumerate(e.args[half:]):
        site.typed_argument(root, OBJECT, Mode.READ, i, "`except`")
    site.derive(e, f"{NAME}_caught", words=tuple(map(word, e.args[:half])))
    return BOOL


def kept(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.typed_argument(e.args[0], OBJECT, Mode.READ, 0, "a name of the module")
    site.derive(e, f"{NAME}_held")
    return OBJECT


def thrown(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.typed_argument(e.args[0], OBJECT, Mode.READ, 0, "an exception")
    site.derive(e, f"{NAME}_thrown")
    return NONE


def started(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.typed_argument(e.args[0], OBJECT, Mode.READ, 0, "`await`")
    site.derive(e, f"{NAME}_started")
    return FUTURE


def shown(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.arguments[e] = e.args[1:]
    site.typed_argument(e.args[1], OBJECT, Mode.READ, 0, "a name of the module")
    site.derive(e, f"{NAME}_shown", words=(word(e.args[0]),))
    return NONE


def marking(kind: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.arguments[e] = []
        site.derive(e, f"{NAME}_{kind}", words=tuple(map(word, e.args)))
        return NONE

    return check


def leaving(kind: str, types: tuple[Type, ...], result: Type) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        for i, (a, t) in enumerate(zip(e.args, types, strict=True)):
            site.typed_argument(a, t, Mode.READ, i, "`with`")
        site.derive(e, f"{NAME}_{kind}")
        return result

    return check


def step(kind: str, named: int) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        words = [word(a) for a in e.args[:named]]
        for k in e.keywords:
            if k.arg is None:
                raise unpacked(k.value)
        layout = hand_over(site, e, [*e.args[named:], *(k.value for k in e.keywords)])
        made = result_type(site, e, expected)
        names = [k.arg for k in e.keywords if k.arg is not None]
        site.derive(e, f"{NAME}_{kind}", words=(shown_call(e), layout, *words, *names))
        return made

    return check
