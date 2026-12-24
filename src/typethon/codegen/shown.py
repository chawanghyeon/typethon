from typethon.codegen.c_names import mangle
from typethon.codegen.values import passed
from typethon.middle.types import (
    BYTES,
    COMPOUND,
    EXCEPTION,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    EnumT,
    OpaqueT,
    OptT,
    Prim,
    TaskT,
    Type,
    UnionT,
    is_copy,
    is_record,
)


def str_item(t: Type, ptr: str) -> str:
    if t == STR:
        return f"tt_print_str({ptr});"
    if isinstance(t, OptT | UnionT | ClassT | DynT) or is_record(t):
        return f"tt_print_{mangle(t)}({ptr});"
    if isinstance(t, EnumT):
        return f"tt_print_{mangle(t)}(*{ptr});"
    if isinstance(t, OpaqueT):
        return f"tt_print_{mangle(t)}({'*' if is_copy(t) else ''}{ptr});"
    return f"tt_print_exception({ptr});" if t == EXCEPTION else repr_item(t, ptr)


def repr_item(t: Type, ptr: str) -> str:
    if isinstance(t, COMPOUND):
        return f"tt_repr_{mangle(t)}({ptr});"
    if t in (STR, BYTES):
        return f"tt_repr_{'str' if t == STR else 'bytes'}({ptr});"
    if isinstance(t, BoxFnT | TaskT):
        return f'tt_out_text("<{"function" if isinstance(t, BoxFnT) else "Task"}>");'
    if isinstance(t, EnumT):
        return f"tt_repr_{mangle(t)}(*{ptr});"
    if t == EXCEPTION or isinstance(t, OpaqueT):
        return f"tt_repr_{mangle(t)}({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}(*{ptr});"


def captured(shown: str) -> str:
    return f"tt_text text = {{0}}; tt_text *was = tt_capture(&text); {shown} tt_capture(was);"


def raise_shown(error: str, shown: str, after: str) -> str:
    return f"{captured(shown)} tt_raise_text({error}, &text, text.len, line); {after}"


def shown_functions(t: Type) -> list[str]:
    arg, ptr = passed(t, "p")
    return [
        f"static tt_str tt_{name}_of_{mangle(t)}({arg}) {{ {captured(item(t, ptr))} return tt_text_str(&text); }}"
        for name, item in (("str", str_item), ("repr", repr_item))
    ]


def shown_fields(name: str | None, fields: list[tuple[str, Type, str]], tail: str = "tt_out_char(')');") -> str:
    items = ' tt_out_text(", "); '.join(
        (f'tt_out_text("{label}="); ' if label else "") + repr_item(t, ptr) for label, t, ptr in fields
    )
    head = "tt_out_char('(');" if name is None else f'tt_out_text("{name}(");'
    return f"{head} {items} {tail}"
