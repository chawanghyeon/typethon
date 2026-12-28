import ast
from functools import partial

from typethon.codegen.c_names import crossing_name, ctype, printed_name, shown_apart
from typethon.codegen.containers import contained, named_types
from typethon.codegen.error_codes import error_code
from typethon.codegen.exports import Crossing, made_outside
from typethon.codegen.keys import HashedT
from typethon.codegen.python_calls import doc_text
from typethon.codegen.raised_classes import extended
from typethon.codegen.shelves import Shelf
from typethon.middle.library import Libraries
from typethon.middle.program import Program
from typethon.middle.types import ClassT, DictT, OptT, SetT, Type, UnionT, components, hashable
from typethon.mir.body import Body

NOWHERE = ast.Pass(lineno=1, col_offset=0, end_lineno=1, end_col_offset=0)


def error_homes(libraries: Libraries) -> str:
    rows = [f'{{{error_code(name)}, "{module}", "{name}"}}, ' for name, module in libraries.error_homes.items()]
    return f"static const tt_py_home tt_py_error_homes[] = {{{''.join(rows)}{{TT_PYTHON_ERROR, NULL, NULL}}}};"


def adopted(prog: Program) -> str:
    flags = "".join(f"{str(made_outside(prog, name) is not None).lower()}, " for name in prog.exceptions)
    return f"static const bool tt_py_from_library[] = {{{flags}false}};"


def base_types(prog: Program, name: str) -> tuple[str, str]:
    order, bases = list(prog.exceptions), prog.exceptions.bases_of(name)
    types = [
        f"tt_py_exceptions[{order.index(b)}]" if b in prog.exceptions else f"tt_py_error_type({error_code(b)}, true)"
        for b in bases
    ]
    if len(types) == 1:
        return "tt_py_add_exception", types[0]
    return "tt_py_add_derived", f"PyTuple_Pack({len(types)}, {', '.join(types)})"


def exception_types(prog: Program, crossing: Crossing, shelf: Shelf) -> str:
    parts: list[str] = []
    for k, e in enumerate(prog.exceptions):
        place, source = f"tt_py_exceptions[{k}]", made_outside(prog, e)
        maker, base = base_types(prog, e)
        doc = doc_text(prog.docs.get(e))
        shown = f'{shelf.at(e)}, "{shelf.home(e)}.{e}", {doc}, {base}, {int(shelf.shows(e))}'
        made = f"!({place} = {maker}({shown}))"
        made += extended(crossing.thrown, e, place)
        found = f'!({place} = tt_py_attribute("{source[0]}", "{source[1]}", true)) && ' if source else ""
        parts.append(f" || ({found}({made}))")
    return "".join(parts)


def single(t: Type) -> list[Type]:
    return [part for inner in components(t) for part in single(inner)] if isinstance(t, OptT | UnionT) else [t]


def classes_in(t: Type) -> list[ClassT]:
    return [*([t] if isinstance(t, ClassT) else []), *(c for part in components(t) for c in classes_in(part))]


def lost_keys(prog: Program, bodies: list[Body], crossing: Crossing) -> list[Type]:
    held = [t for t in named_types(prog, bodies, contained) if isinstance(t, DictT | SetT)]
    keys = [k for t in held for k in single(t.key if isinstance(t, DictT) else t.elem)]
    apart = {printed_name(k): k for k in keys if hashable(k) and (isinstance(k, HashedT) or shown_apart(k))}
    known = [k for k in apart.values() if set(map(crossing_name, classes_in(k))) <= crossing.entered]
    return [k for k in known if crossing.crosses(partial(list, [k]), NOWHERE, False)]


def key_makers(keys: list[Type]) -> list[str]:
    named = {printed_name(k): k for k in keys}
    makers = [
        f"static PyObject *tt_py_key_{name}(void *key) {{ return tt_py_of_{crossing_name(k)}(({ctype(k)} *)key); }}"
        for name, k in named.items()
    ]
    rows = "".join(f"{{(void (*)(void))tt_key_error_{name}, tt_py_key_{name}}}, " for name in named)
    return [*makers, f"static const tt_py_key tt_py_lost_keys[] = {{{rows}{{NULL, NULL}}}};"]
