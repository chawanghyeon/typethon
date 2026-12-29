from collections.abc import Callable

from typethon.codegen.c_names import ctype, mangle
from typethon.middle.types import TEXTS, ClassT, Fields, OptT, TupleT, Type, UnionT, is_copy
from typethon.mir.body import LocalDecl


def zero(t: Type) -> str:
    return "tt_no_str()" if t in TEXTS else f"({ctype(t)}){{0}}"


def drop(t: Type, ptr: str) -> str:
    return f"tt_drop_{mangle(t)}({ptr});"


def members(t: Type, fields: Fields) -> list[tuple[Type, str]]:
    if isinstance(t, TupleT):
        return [(e, f"f{i}") for i, e in enumerate(t.elems)]
    assert isinstance(t, ClassT)
    return [(ft, f"f_{fn}") for fn, ft in fields[t.name].items()]


def duplicate(t: Type, item: str) -> str:
    return item if is_copy(t) else f"tt_copy_{mangle(t)}(&{item})"


def live_entry(gone: str, i: str) -> str:
    return f"(!({gone})->len || !({gone})->data[{i}])"


def passed(t: Type, name: str) -> tuple[str, str]:
    return (f"{ctype(t)} {name}", f"&{name}") if is_copy(t) else (f"{ctype(t)} *{name}", name)


def owner_functions(t: Type, drops: str, copies: str) -> list[str]:
    m, ct = mangle(t), ctype(t)
    return [
        f"static void tt_drop_{m}({ct} *p) {{ {drops} }}",
        f"static {ct} tt_copy_{m}({ct} *p) {{ {ct} r = *p; {copies} return r; }}",
    ]


def held_as(t: UnionT, member: Type, value: str) -> str:
    return f"tt_as{t.members.index(member)}_{mangle(t)}({value})"


def variants(t: UnionT, each: Callable[[Type, str], str], tag: str, members: list[int] | None = None) -> str:
    chosen = range(len(t.members)) if members is None else members
    branches = [f"if ({tag} == {i}) {{ {each(t.members[i], f'm{i}[0]')} }}" for i in chosen]
    if members is None:
        branches[-1] = branches[-1][branches[-1].index("{") :]
    return " else ".join(branches)


def declared_type(decl: LocalDecl) -> str:
    if decl.nullable:
        assert isinstance(decl.ty, OptT)
        return ctype(decl.ty.inner) + " *"
    return ctype(decl.ty) + (" *" if decl.ref else "")
