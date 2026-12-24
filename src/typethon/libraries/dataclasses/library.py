import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.dataclasses.asdict import HIDDEN, lower_asdict
from typethon.libraries.dataclasses.functions import FUNCTIONS, NO, YES, lower_dataclass_functions
from typethon.libraries.json.forms import ANY
from typethon.middle.library import Expansion, Library, Phase, Site, Stage
from typethon.middle.natives import PREFIX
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
    OptT,
    Type,
    VarTupleT,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import part_of
from typethon.syntax.walk import walk

ASDICT_ADVICE = (
    "pass a dataclass whose fields are `int`, `float`, `bool`, `str`, optionals, lists, dicts with `str` keys "
    "and such dataclasses"
)


def written_otherwise(t: Type) -> str:
    return f"a value of type {show(t)} would be written differently from CPython's `asdict`"


def container_problem(t: Type, site: Site, seen: tuple[str, ...]) -> str | None:
    if isinstance(t, VarTupleT):
        return "a tuple stays a tuple in CPython's `asdict`"
    if isinstance(t, DictT) and t.key != STR:
        return "a dict key that is not a `str` would be written as text"
    assert isinstance(t, OptT | ListT | DictT)
    inner = t.inner if isinstance(t, OptT) else t.elem if isinstance(t, ListT) else t.value
    return asdict_problem(inner, site, seen)


def class_problem(t: ClassT, site: Site, seen: tuple[str, ...]) -> str | None:
    if site.maker(t.name) == "pydantic":
        return f"`{t.name}` is a pydantic model, and `asdict` raises TypeError for it; use `model_dump()`"
    fields = site.dataclass_fields(t.name)
    if fields is None:
        return written_otherwise(t)
    if t.name in seen:
        return None
    found = (asdict_problem(ft, site, (*seen, t.name)) for ft in fields.values())
    return next((p for p in found if p is not None), None)


def asdict_problem(t: Type, site: Site, seen: tuple[str, ...] = ()) -> str | None:
    if t in (INT, JSONV, FLOAT, BOOL, STR, NONE):
        return None
    if isinstance(t, OptT | ListT | DictT):
        return container_problem(t, site, seen)
    if isinstance(t, ClassT):
        return class_problem(t, site, seen)
    return written_otherwise(t)


def asdict(site: Site, e: ast.Call, expected: Type | None) -> Type:
    given = e.args[0]
    text = site.call_instead(e, f"{PREFIX}model_dumps", e.args, [])
    t = site.types[given]
    problem = asdict_problem(t, site) if isinstance(t, ClassT) else "it takes a dataclass object"
    if problem is not None:
        raise error_at(given, Code.INVALID_ARGUMENT_TYPE, f"`asdict` of {show(t)}: {problem}", help_only(ASDICT_ADVICE))
    return text


def copyable(t: Type) -> bool:
    if isinstance(t, OptT):
        return copyable(t.inner)
    return t in (INT, FLOAT, BOOL, STR, NONE) or isinstance(t, EnumT)


def plain_path(e: ast.expr) -> bool:
    return all(isinstance(n, ast.Name | ast.Attribute | ast.Load) for n in walk(e))


def owner_of(site: Site, first: ast.expr) -> str | None:
    named = site.named_class(first)
    t = site.expr(first, None, Mode.READ) if named is None else None
    return t.name if isinstance(t, ClassT | DynT) else named


def one_object(e: ast.Call, name: str) -> None:
    if not e.args or isinstance(e.args[0], ast.Starred) or (name != "replace" and (len(e.args) > 1 or e.keywords)):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one dataclass object")


def owner_class(site: Site, e: ast.Call, name: str) -> str:
    one_object(e, name)
    owner = owner_of(site, e.args[0])
    if owner is None or site.dataclass_fields(owner) is None:
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes an object of a dataclass")
    return owner


def is_dataclass(site: Site, e: ast.Call, expected: Type | None) -> Type:
    one_object(e, "is_dataclass")
    owner = owner_of(site, e.args[0])
    known = owner is not None and site.dataclass_fields(owner) is not None
    return site.call_instead(e, YES if known else NO, [], [])


def astuple(site: Site, e: ast.Call, expected: Type | None) -> Type:
    owner = owner_class(site, e, "astuple")
    if site.named_class(e.args[0]) is not None or not site.is_function(f"{owner}__astuple"):
        raise error_at(
            e.args[0],
            Code.INVALID_ARGUMENT_TYPE,
            "`astuple` takes an object whose fields are `int`, `float`, `bool`, `str`, enums or optionals of "
            f"them, which `{owner}` does not have",
        )
    return site.call_instead(e, f"{owner}__astuple", e.args, [])


def fields(site: Site, e: ast.Call, expected: Type | None) -> Type:
    owner = owner_class(site, e, "fields")
    if not site.is_function(f"{owner}__fields"):
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`fields` of `{owner}` is not available")
    if site.named_class(e.args[0]) is None and not plain_path(e.args[0]):
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, "`fields` takes a variable or a class name")
    return site.call_instead(e, f"{owner}__fields", [], [])


def new_values(site: Site, e: ast.Call, owner: str) -> dict[str, ast.keyword]:
    first = e.args[0]
    given = {kw.arg: kw for kw in e.keywords if kw.arg is not None}
    if site.named_class(first) is not None or len(e.args) > 1 or len(given) != len(e.keywords) or not plain_path(first):
        raise error_at(
            e, Code.INVALID_ARGUMENTS, "`replace` takes a variable or a field of one, then the new values as keywords"
        )
    held = site.dataclass_fields(owner) or {}
    unknown = next((k for k in given if k not in held), None)
    if unknown is not None:
        raise error_at(given[unknown], Code.INVALID_ARGUMENTS, f"`{owner}` has no field `{unknown}`")
    for name, t in held.items():
        if name not in given and not copyable(t):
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
    reads = {name: site.read_again(first) for name in site.dataclass_fields(owner) or () if name not in given}
    keywords += [placed(ast.keyword(name, part_of(read, name, first)), e) for name, read in reads.items()]
    site.work_out_once(e, first, list(reads.values()))
    return site.call_instead(e, owner, [], keywords)


def write_asdict(tree: ast.Module, expansion: Expansion) -> None:
    if lower_asdict(tree, expansion.errors):
        expansion.needs.add(ANY)


def add_functions(tree: ast.Module, expansion: Expansion) -> None:
    lower_dataclass_functions(tree, expansion.errors)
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
    rewritten={"dataclasses": FUNCTIONS},
    stages=(
        Stage(Phase.FLAGS, add_functions),
        Stage(Phase.MODELS, write_asdict),
    ),
)
