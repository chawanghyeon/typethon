from typethon.codegen.c_names import ctype
from typethon.middle.program import Program
from typethon.middle.types import (
    ClassT,
    DictT,
    FrozenSetT,
    ListT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    dict_fields,
    embedded,
    variant_fields,
)


def is_boxed(t: Type, boxed: set[str]) -> bool:
    return isinstance(t, OptT) and isinstance(t.inner, ClassT) and t.inner.name in boxed


def in_box(t: Type, boxes: set[str]) -> bool:
    return isinstance(t, ClassT) and t.name in boxes


def struct_order(prog: Program, roots: list[Type]) -> list[Type]:
    order: list[Type] = []
    seen: set[Type] = set()
    boxed = prog.boxed()

    def visit(t: Type) -> None:
        t = SetT(t.elem) if isinstance(t, FrozenSetT) else t
        if not isinstance(t, ClassT | DictT | SetT | OptT | TupleT | UnionT) or t in seen:
            return
        seen.add(t)
        if isinstance(t, ClassT):
            deps = list(prog.classes[t.name].fields.values())
        else:
            held = isinstance(t, UnionT)
            deps = [] if is_boxed(t, boxed) else [e for e in embedded(t) if not (held and in_box(e, boxed))]
        for dep in deps:
            visit(dep)
        order.append(t)

    for t in roots:
        visit(t)
    return order


def struct_def(prog: Program, t: Type) -> str:
    if isinstance(t, ClassT):
        fields = " ".join(f"{ctype(ft)} f_{fn};" for fn, ft in prog.classes[t.name].fields.items())
        return f"struct {ctype(t)} {{ {fields or 'char unused;'} }};"
    if isinstance(t, DictT):
        return (
            f"struct {ctype(t)} {{ {' '.join(f'{ctype(ft)} {name};' for name, ft in dict_fields(t).items())} "
            "int64_t *slots; int64_t nslots; int64_t used; int64_t spent; };"
        )
    if isinstance(t, SetT):
        return (
            f"struct {ctype(t)} {{ {ctype(ListT(t.elem))} keys; int64_t *hashes; uint8_t *live; "
            "int64_t fill, used, finger; };"
        )
    if isinstance(t, OptT):
        pointer = "*" if is_boxed(t, prog.boxed()) else ""
        return f"struct {ctype(t)} {{ bool has; {ctype(t.inner)} {pointer}val; }};"
    if isinstance(t, UnionT):
        boxes = prog.boxed()
        fields = " ".join(
            f"{ctype(e)} *{name};" if in_box(e, boxes) else f"{ctype(e)} {name}[1];"
            for e, name in zip(t.members, variant_fields(t), strict=True)
        )
        return f"struct {ctype(t)} {{ int64_t tag; union {{ {fields} }}; }};"
    assert isinstance(t, TupleT)
    fields = " ".join(f"{ctype(e)} f{i};" for i, e in enumerate(t.elems))
    return f"struct {ctype(t)} {{ {fields} }};"
