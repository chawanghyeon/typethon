import ast
from collections.abc import Iterable
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.dataclasses.asdict import HIDDEN, lower_asdict
from typethon.libraries.dataclasses.functions import FUNCTIONS, NO, YES, lower_dataclass_functions
from typethon.libraries.dataclasses.values import as_dict
from typethon.libraries.json.forms import ANY
from typethon.middle.json_keys import json_key
from typethon.middle.library import Derived, Expansion, Library, Phase, Site, Stage
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    ListT,
    Mode,
    NamedT,
    OpaqueT,
    OptT,
    TupleT,
    Type,
    UnionT,
    components,
    immutable,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import impure, is_none
from typethon.syntax.new_nodes import called, conjunction, is_present, loaded, part_of, tuple_of
from typethon.syntax.walk import walk

ASDICT_ADVICE = (
    "pass a dataclass whose fields are numbers, texts, enums, dates, `Decimal`, `UUID`, `Path`, tuples, lists, "
    'dicts and such dataclasses, or write the dict out, as `{"name": x.name, "tags": sorted(x.tags)}`'
)


def not_held(t: Type) -> str:
    return f"the dict it gives is an `Any`, which does not hold a value of type {show(t)}"


def first_problem(parts: Iterable[Type], site: Site, seen: tuple[str, ...]) -> str | None:
    found = (asdict_problem(part, site, seen) for part in parts)
    return next((p for p in found if p is not None), None)


def record_problem(t: NamedT, site: Site) -> str | None:
    if site.is_function(f"{t.name}____str__"):
        return f"`{t.name}` has a `__str__` of its own, which the dict does not keep"
    if any(map(holds_object, t.elems)):
        return f"`{t.name}` holds an object, which CPython's `asdict` makes a dict inside the named tuple"
    return first_problem(t.elems, site, ())


def holds_object(t: Type) -> bool:
    return (isinstance(t, ClassT | DynT) and t != JSONV) or any(map(holds_object, components(t)))


def class_problem(t: ClassT, site: Site, seen: tuple[str, ...]) -> str | None:
    if site.maker(t.name) == "pydantic":
        return f"`{t.name}` is a pydantic model, and `asdict` raises TypeError for it; use `model_dump()`"
    fields = site.dataclass_fields(t.name)
    if fields is None:
        return not_held(t)
    return None if t.name in seen else first_problem(fields.values(), site, (*seen, t.name))


def asdict_problem(t: Type, site: Site, seen: tuple[str, ...] = ()) -> str | None:
    if t in (INT, JSONV, FLOAT, BOOL, STR, NONE) or isinstance(t, EnumT | OpaqueT):
        return None
    if isinstance(t, NamedT):
        return record_problem(t, site)
    if isinstance(t, ClassT):
        return class_problem(t, site, seen)
    if isinstance(t, OptT | ListT | TupleT | UnionT) or (isinstance(t, DictT) and json_key(t.key)):
        return first_problem(components(t), site, seen)
    return not_held(t)


def asdict(site: Site, e: ast.Call, expected: Type | None) -> Type:
    [t] = site.args(e, [(None, Mode.READ)], "`asdict`")
    problem = asdict_problem(t, site) if isinstance(t, ClassT) else "it takes a dataclass object"
    if problem is not None:
        message = f"`asdict` of {show(t)}: {problem}"
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, message, help_only(ASDICT_ADVICE))
    site.derive(e, "as_dict")
    return JSONV


def plain_path(e: ast.expr) -> bool:
    return all(isinstance(n, ast.Name | ast.Attribute | ast.Load) for n in walk(e))


def one_answer(site: Site, owner: str, heir: str, name: str) -> bool:
    held, others = site.dataclass_fields(owner), site.dataclass_fields(heir)
    return held is None or (name != "replace" and (others is None or list(others) == list(held)))


def other_class(first: ast.expr, name: str, owner: str, heir: str) -> CompileError:
    message = f"`{name}` goes by the class of the object, and this `{owner}` may be a `{heir}`"
    advice = f"call it in a method of `{owner}`, as `{name}(self)`, where `self` has the class of the object"
    return error_at(first, Code.INVALID_ARGUMENT_TYPE, message, help_only(advice))


def check_heir(site: Site, first: ast.expr, name: str, owner: str, heir: str) -> None:
    if heir == owner or one_answer(site, owner, heir, name):
        return
    raise other_class(first, name, owner, heir)


def owner_of(site: Site, first: ast.expr, name: str) -> str | None:
    named = site.named_class(first)
    t = site.expr(first, None, Mode.READ) if named is None else None
    if isinstance(t, DynT):
        site.for_each_held(t.name, first, partial(check_heir, site, first, name, t.name))
    return t.name if isinstance(t, ClassT | DynT) else named


def one_object(e: ast.Call, name: str) -> None:
    if not e.args or isinstance(e.args[0], ast.Starred) or (name != "replace" and (len(e.args) > 1 or e.keywords)):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one dataclass object")


def owner_class(site: Site, e: ast.Call, name: str) -> str:
    one_object(e, name)
    owner = owner_of(site, e.args[0], name)
    if owner is None or site.dataclass_fields(owner) is None:
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes an object of a dataclass")
    return owner


def is_dataclass(site: Site, e: ast.Call, expected: Type | None) -> Type:
    one_object(e, "is_dataclass")
    first = e.args[0]
    owner = site.named_class(first)
    if owner is not None or is_none(first):
        return site.call_instead(e, YES if owner is not None and site.is_dataclass(owner) else NO, [], [])
    [t] = site.args(e, [(None, Mode.READ)], "`is_dataclass`")
    if t == NONE:
        raise error_at(first, Code.INVALID_ARGUMENT_TYPE, "`is_dataclass` takes a value, and this one is always None")
    names = [name for held in objects_in(t) for name in dataclasses_from(site, held.name, isinstance(held, DynT))]
    for held in objects_in(t):
        if isinstance(held, DynT) and not site.is_dataclass(held.name):
            site.for_each_held(held.name, first, partial(check_tested, site, first, held.name, set(heirs(site, names))))
    if not names or not holds_other(site, t):
        site.template(e, f"((void)({{0}}), {'true' if names else 'false'})")
        return BOOL
    return site.rewritten_call(e, dataclass_test(site, e, t, names))


def objects_in(t: Type) -> list[ClassT | DynT]:
    if isinstance(t, OptT | UnionT):
        return [held for part in components(t) for held in objects_in(part)]
    return [t] if isinstance(t, ClassT | DynT) else []


def heirs(site: Site, names: Iterable[str]) -> list[str]:
    return [found for name in names for found in (name, *heirs(site, site.subclasses(name)))]


def dataclasses_from(site: Site, name: str, below: bool) -> list[str]:
    if site.is_dataclass(name):
        return [name]
    return [found for heir in site.subclasses(name) for found in dataclasses_from(site, heir, True)] if below else []


def check_tested(site: Site, first: ast.expr, owner: str, tested: set[str], heir: str) -> None:
    if site.is_dataclass(heir) and heir not in tested:
        raise other_class(first, "is_dataclass", owner, heir)


def holds_other(site: Site, t: Type) -> bool:
    if isinstance(t, UnionT):
        return any(holds_other(site, part) for part in t.members)
    return not isinstance(t, ClassT | DynT) or not site.is_dataclass(t.name)


def one_test(e: ast.Call, t: Type, names: list[str], several: bool) -> None:
    problem = f"whether this {show(t)} is a dataclass takes more than one test"
    held = {part.name for part in objects_in(t)}
    below = next((name for name in names if isinstance(t, UnionT) and name not in held), None)
    if below is not None:
        advice = help_only(f"test the class above `{below}` with `isinstance` first, and call `is_dataclass` after it")
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, problem, advice)
    if several and not plain_path(e.args[0]):
        problem += ", and each would work it out again"
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, problem, help_only("keep the value in a variable first"))


def dataclass_test(site: Site, e: ast.Call, t: Type, names: list[str]) -> ast.expr:
    first, held = e.args[0], t.inner if isinstance(t, OptT) else t
    tests = [is_present(first, e)] if isinstance(t, OptT) else []
    if not holds_other(site, held):
        return conjunction(tests, e)
    asked = [loaded(name, e) for name in names]
    given = [tuple_of([*asked], e)] if isinstance(held, UnionT) and len(asked) > 1 else [*asked]
    one_test(e, held, names, len(tests) + len(given) > 1)
    plain = plain_path(first)
    found: list[ast.expr] = [
        called("isinstance", [site.read_twice(first) if plain else first, one], e) for one in given
    ]
    return conjunction([*tests, found[0] if len(found) == 1 else placed(ast.BoolOp(ast.Or(), found), e)], e)


def astuple(site: Site, e: ast.Call, expected: Type | None) -> Type:
    owner = owner_class(site, e, "astuple")
    if site.named_class(e.args[0]) is not None or not site.is_function(f"${owner}__astuple"):
        raise error_at(
            e.args[0],
            Code.INVALID_ARGUMENT_TYPE,
            "`astuple` takes an object whose fields are values that never change, dataclasses without subclasses, or "
            f"lists, dicts, sets and tuples of them, which `{owner}` does not have",
        )
    return site.call_instead(e, f"${owner}__astuple", e.args, [])


def fields(site: Site, e: ast.Call, expected: Type | None) -> Type:
    owner = owner_class(site, e, "fields")
    if not site.is_function(f"${owner}__fields"):
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`fields` of `{owner}` is not available")
    if site.named_class(e.args[0]) is None and not plain_path(e.args[0]):
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, "`fields` takes a variable or a class name")
    return site.call_instead(e, f"${owner}__fields", [], [])


def settled(site: Site, first: ast.expr) -> bool:
    return site.is_place(first) and not impure(first)


def new_values(site: Site, e: ast.Call, owner: str) -> dict[str, ast.keyword]:
    first = e.args[0]
    given = {kw.arg: kw for kw in e.keywords if kw.arg is not None}
    alone = len(e.args) == 1 and len(given) == len(e.keywords)
    if site.named_class(first) is not None or not alone:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`replace` takes an object, then the new values as keywords")
    held = site.dataclass_fields(owner) or {}
    if given.keys() >= held.keys() and not settled(site, first):
        message = "`replace` with a value for every field drops the object it is given"
        raise error_at(first, Code.INVALID_ARGUMENTS, message, help_only(f"write `{owner}(...)` with the values"))
    unknown = next((k for k in given if k not in held), None)
    if unknown is not None:
        raise error_at(given[unknown], Code.INVALID_ARGUMENTS, f"`{owner}` has no field `{unknown}`")
    for name, t in held.items():
        if name not in given and not immutable(t):
            raise error_at(
                first,
                Code.INVALID_ARGUMENT_TYPE,
                f"`replace` would share the field `{name}` with the old object in CPython, which typethon cannot",
                help_only(f"pass `{name}=` with a new value, as `{name}=list({name})` copies a list"),
            )
    return given


def replace(site: Site, e: ast.Call, expected: Type | None) -> Type:
    owner = owner_class(site, e, "replace")
    first, given = e.args[0], new_values(site, e, owner)
    keywords = [placed(ast.keyword(name, kw.value), e) for name, kw in given.items()]
    kept = [name for name in site.dataclass_fields(owner) or () if name not in given]
    reads = site.reads_of(first, len(kept))
    held = [placed(ast.keyword(name, part_of(r, name, first)), e) for name, r in zip(kept, reads, strict=True)]
    if not settled(site, first):
        return site.call_instead(e, owner, [], [*held, *keywords])
    site.work_out_once(e, first, reads)
    return site.call_instead(e, owner, [], [*keywords, *held])


def write_asdict(tree: ast.Module, expansion: Expansion) -> None:
    if lower_asdict(tree, expansion.errors):
        expansion.needs.add(ANY)


def add_functions(tree: ast.Module, expansion: Expansion) -> None:
    lower_dataclass_functions(tree, expansion)
    expansion.called |= {YES, NO}


LIBRARY = Library(
    "dataclasses",
    functions={
        f"{HIDDEN}replace": replace,
        f"{HIDDEN}astuple": astuple,
        f"{HIDDEN}fields": fields,
        f"{HIDDEN}is_dataclass": is_dataclass,
        f"{HIDDEN}asdict": asdict,
    },
    derived={"as_dict": Derived(as_dict, runs=True)},
    rewritten={"dataclasses": FUNCTIONS},
    stages=(
        Stage(Phase.FLAGS, add_functions),
        Stage(Phase.MODELS, write_asdict),
    ),
)
