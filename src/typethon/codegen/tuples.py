from collections.abc import Mapping

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.folds import pair_extremes
from typethon.codegen.keys import key_functions
from typethon.codegen.shown import shown_fields, user_text
from typethon.codegen.text_parts import PARTED, partition_functions
from typethon.codegen.values import drop, owner_functions
from typethon.middle.program import Program
from typethon.middle.types import NamedT, TupleT, extreme_item, hashable, is_copy, printable


def tuple_repr(t: TupleT, names: Mapping[str, str]) -> str:
    if isinstance(t, NamedT):
        parts = [(n, e, f"&p->f{i}") for i, (n, e) in enumerate(zip(t.names, t.elems, strict=True))]
        return shown_fields(names.get(t.name, t.name), parts)
    fields = [("", e, f"&p->f{i}") for i, e in enumerate(t.elems)]
    return shown_fields(None, fields, 'tt_out_text(",)");' if len(t.elems) == 1 else "tt_out_char(')');")


def named_text(t: NamedT, texts: Mapping[str, str]) -> list[str]:
    m, own = mangle(t), texts.get(t.name)
    shown = f"tt_repr_{m}(p);" if own is None else user_text(own, "*p" if is_copy(t) else "p")
    return [f"static void tt_print_{m}({ctype(t)} *p) {{ {shown} }}"]


def tuple_functions(t: TupleT, prog: Program) -> list[str]:
    m, ct = mangle(t), ctype(t)
    owned = [(i, e) for i, e in enumerate(t.elems) if not is_copy(e)]
    defs: list[str] = []
    if owned:
        drops = " ".join(drop(e, f"&p->f{i}") for i, e in reversed(owned))
        copies = " ".join(f"r.f{i} = tt_copy_{mangle(e)}(&p->f{i});" for i, e in owned)
        defs += owner_functions(t, drops, copies)
    if printable(t):
        defs.append(f"static void tt_repr_{m}({ct} *p) {{ {tuple_repr(t, prog.class_names)} }}")
        defs += named_text(t, prog.texts) if isinstance(t, NamedT) else []
    if t in PARTED:
        defs += partition_functions(ct, ctype(PARTED[t]))
    if extreme_item(t):
        defs += pair_extremes(t)
    return defs + (key_functions(t) if hashable(t) else [])
