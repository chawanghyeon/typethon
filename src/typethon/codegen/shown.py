from typethon.codegen.c_definitions import defined_name
from typethon.codegen.c_names import c_function, mangle, printed_name
from typethon.codegen.values import passed
from typethon.middle.types import (
    BOOL,
    BYTES,
    COMPOUND,
    EXCEPTION,
    FLOAT,
    INT,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    EnumT,
    NamedT,
    NewT,
    OpaqueT,
    OptT,
    Prim,
    TaskT,
    Type,
    UnionT,
    is_copy,
    is_record,
)


def holds_text(t: Type) -> bool:
    return isinstance(t, OpaqueT) or not isinstance(t, Prim) or t in (STR, BYTES, INT, FLOAT, BOOL, NONE, EXCEPTION)


def str_item(t: Type, ptr: str) -> str:
    if t == STR:
        return f"tt_print_str({ptr});"
    if isinstance(t, OptT | UnionT | ClassT | DynT | NamedT) or is_record(t):
        return f"tt_print_{printed_name(t)}({ptr});"
    if isinstance(t, EnumT):
        return f"tt_print_{mangle(t)}(*{ptr});"
    if isinstance(t, OpaqueT):
        return f"tt_print_{mangle(t)}({'*' if is_copy(t) else ''}{ptr});"
    return f"tt_print_exception({ptr});" if t == EXCEPTION else repr_item(t, ptr)


def repr_item(t: Type, ptr: str) -> str:
    if isinstance(t, COMPOUND):
        return f"tt_repr_{printed_name(t)}({ptr});"
    if t in (STR, BYTES):
        shown = f"tt_repr_{'str' if t == STR else 'bytes'}({ptr});"
        made = t.twin.text_class if isinstance(t, NewT) and t.twin else ""
        return f"tt_out_text(\"{made}(\"); {shown} tt_out_char(')');" if made else shown
    if isinstance(t, BoxFnT | TaskT):
        return f'tt_out_text("<{"function" if isinstance(t, BoxFnT) else "Task"}>");'
    if isinstance(t, EnumT):
        return f"tt_repr_{mangle(t)}(*{ptr});"
    if t == EXCEPTION or isinstance(t, OpaqueT):
        return f"tt_repr_{mangle(t)}({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}(*{ptr});"


def user_text(func: str, given: str = "p") -> str:
    return (
        f"if (tt_unwinding) return; tt_text *was = tt_capture(NULL); tt_str s = {c_function(func)}({given}); "
        "tt_capture(was); if (!tt_unwinding) tt_print_str(&s); tt_drop_str(&s);"
    )


def captured(shown: str) -> str:
    return f"tt_text text = {{0}}; tt_text *was = tt_capture(&text); {shown} tt_capture(was);"


def raise_shown(error: str, shown: str, after: str) -> str:
    return f"{captured(shown)} tt_raise_text({error}, &text, text.len, line); {after}"


def shown_functions(t: Type) -> list[str]:
    arg, ptr = passed(t, "p")
    return [
        f"static tt_str tt_{name}_of_{printed_name(t)}({arg}) {{ {captured(item(t, ptr))} return tt_text_str(&text); }}"
        for name, item in (("str", str_item), ("repr", repr_item))
    ]


def shown_fields(name: str | None, fields: list[tuple[str, Type, str]], tail: str = "tt_out_char(')');") -> str:
    items = ' tt_out_text(", "); '.join(
        (f'tt_out_text("{label}="); ' if label else "") + repr_item(t, ptr) for label, t, ptr in fields
    )
    head = "tt_out_char('(');" if name is None else f'tt_out_text("{name}(");'
    return f"{head} {items} {tail}"


def shown_as(t: Type, made: list[str]) -> list[str]:
    known = {f"tt_{name}_{mangle(t)}": f"tt_{name}_{printed_name(t)}" for name in ("print", "repr")}
    found = [(d, defined_name(d)) for d in made]
    return [*(d.replace(f" {name}(", f" {known[name]}(", 1) for d, name in found if name in known), *shown_functions(t)]
