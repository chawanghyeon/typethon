import ast
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from functools import partial

from typethon.codegen.c_names import mangle
from typethon.codegen.intrinsics import narrowed
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import CText, Derived, DerivedCall, Site
from typethon.middle.limits import Limit
from typethon.middle.types import INT, STR, EnumT, ListT, Mode, OptT, Type, shares, show
from typethon.syntax.expressions import is_none, leaves

LISTED = "list"
Kind = Type | str


@dataclass(frozen=True)
class Arg:
    name: str
    kinds: tuple[Kind, ...]
    default: str | None = None
    mode: Mode = Mode.READ
    limit: Limit | None = None
    passed: bool = False
    maybe: bool = False


@dataclass(frozen=True)
class Maybe:
    ret: Type
    c: str
    helper: Callable[[], str] | None = None


@dataclass(frozen=True)
class Entry:
    args: tuple[Arg, ...]
    ret: Type | str
    c: str | Mapping[Type, str]
    unshared: bool = False
    executable: bool = False
    label: str = ""
    helper: Callable[[], str] | None = None
    includes: tuple[str, ...] = ()
    waits: bool = False
    given_none: Maybe | None = None


def arg(
    name: str,
    *kinds: Kind,
    default: str | None = None,
    mode: Mode = Mode.READ,
    limit: Limit | None = None,
    maybe: bool = False,
) -> Arg:
    return Arg(name, kinds, default, mode, limit, maybe=maybe)


def passed(name: str, default: str | None = None, maybe: bool = False) -> Arg:
    return Arg(name, (STR,), default, passed=True, maybe=maybe)


def waiting(made: Entry) -> Entry:
    return replace(made, waits=True)


def entry(ret: Type | str, c: str | Mapping[Type, str], *args: Arg, label: str = "") -> Entry:
    return Entry(args, ret, c, label=label)


def default_of(a: Arg) -> ast.expr | None:
    return None if a.default is None else ast.parse(a.default, mode="eval").body


def none_form(e: Entry, types: Sequence[Type]) -> Maybe | None:
    held = any(a.maybe and isinstance(t, OptT) for a, t in zip(e.args, types, strict=True))
    return e.given_none if held else None


def result(e: Entry, types: list[Type]) -> Type:
    maybe = none_form(e, types)
    if maybe is not None:
        return maybe.ret
    if isinstance(e.ret, str):
        listed = next(t for t in types if isinstance(t, ListT))
        return listed.elem if e.ret == "item" else listed
    return e.ret


def written(entry: Entry, call: DerivedCall) -> CText:
    maybe = none_form(entry, call.types)
    c = maybe.c if maybe is not None else entry.c if isinstance(entry.c, str) else entry.c[call.types[0]]
    listed = next((t for t in call.types if isinstance(t, ListT)), INT)
    limits = [a.limit for a in entry.args]
    text = c.format(*map(narrowed, call.args, limits), m=mangle(listed), line=call.line)
    helpers = (entry.helper, None if maybe is None else maybe.helper)
    definitions = tuple(helper() for helper in helpers if helper is not None)
    return CText(text, definitions, entry.includes, limits=tuple(limits))


def typed(key: str, entry: Entry, site: Site, e: ast.Call, expected: Type | None) -> Type:
    what = entry.label or f"`{key.partition('/')[0]}`"
    if entry.executable and not site.executable:
        raise error_at(e, Code.INVALID_CALL, f"{what} is empty in an extension module: Python's caller owns it")
    site.bind(e, [(p.name, default_of(p)) for p in entry.args], what)
    given = site.arguments.get(e, e.args)
    site.arity(e, given, len(entry.args), what)
    types = [argument(site, a, p, i, what) for i, (a, p) in enumerate(zip(given, entry.args, strict=True))]
    if entry.unshared:
        require_unshared(e, what, types)
    site.derive(e, key)
    return result(entry, types)


def argument(site: Site, a: ast.expr, p: Arg, i: int, what: str) -> Type:
    only = only_type(p)
    absent = p.maybe and any(map(is_none, leaves(a)))
    got = site.expr(a, OptT(only) if absent and only is not None else only, p.mode)
    if isinstance(got, EnumT) and INT in p.kinds:
        return site.typed_argument(a, INT, p.mode, i, what)
    if isinstance(got, OptT) and got.inner == only:
        return got if p.maybe else site.typed_argument(a, got.inner, p.mode, i, what)
    if not any(isinstance(got, ListT) if isinstance(k, str) else got == k for k in p.kinds):
        wanted = " or ".join("a list" if isinstance(k, str) else show(k) for k in p.kinds)
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"argument {i + 1} of {what} must be {wanted}, got {show(got)}")
    return got


def require_unshared(e: ast.Call, what: str, types: list[Type]) -> None:
    item = next(t for t in types if isinstance(t, ListT)).elem
    if shares(item):
        raise error_at(
            e,
            Code.SHARED_REFERENCE,
            f"{what} hands out an item of the list in CPython, so {show(item)} would be shared",
            help_only("pick an index with `random.randrange(len(xs))` and copy that item with `copy.deepcopy`"),
        )


SYSTEM = "system/system.h"


def only_type(a: Arg) -> Type | None:
    kinds = [k for k in a.kinds if not isinstance(k, str)]
    return kinds[0] if len(kinds) == len(a.kinds) == 1 else None


def derived(key: str, entry: Entry) -> Derived:
    takes, gives = tuple(map(only_type, entry.args)), None if isinstance(entry.ret, str) else entry.ret
    return Derived(partial(written, entry), partial(typed, key, entry), takes=takes, gives=gives)


def entries(table: Mapping[str, Entry], *includes: str) -> dict[str, Derived]:
    given = {key: replace(entry, includes=(SYSTEM, *includes, *entry.includes)) for key, entry in table.items()}
    return {key: derived(key, entry) for key, entry in given.items()}
