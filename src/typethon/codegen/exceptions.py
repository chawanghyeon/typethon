from typethon.codegen.c_types import ctype, exception_code, mangle
from typethon.middle.program import Intrinsic, Program
from typethon.middle.types import (
    BOOL,
    EXCEPTION,
    EXCEPTIONS,
    INT,
    STR,
    ClassT,
    ListT,
    OptT,
    ancestors,
)

LIST = ListT(STR)
OPTIONAL = OptT(EXCEPTION)
FAMILIES = ("OSError", "UnicodeError")
KEY_KINDS = {INT: "int", BOOL: "bool", STR: "str"}
CHAIN_KEYS = "e->key == TT_INT_KEY || e->key == TT_BOOL_KEY || e->key == TT_TUPLE_KEY"

EXCEPTION_RENDERS: dict[Intrinsic, str] = {
    Intrinsic.EXC_ARGS: "tt_exception_args({0}, {line})",
    Intrinsic.EXC_NOTES: "tt_exception_notes({0}, {line})",
    Intrinsic.EXC_CAUSE: "tt_exception_cause({0})",
    Intrinsic.EXC_CONTEXT: "tt_exception_context({0})",
    Intrinsic.EXC_SUPPRESSED: "(({0})->suppress)",
    Intrinsic.ADD_NOTE: "tt_exception_add_note({0}, {1})",
    Intrinsic.EXC_OF: "tt_exception_of_{m}({0}, {line})",
    Intrinsic.EXC_HELD: "tt_copy_exception({0})",
    Intrinsic.UNHANDLE: "tt_unhandled({0})",
}
TRACKED = (Intrinsic.EXC_CONTEXT, Intrinsic.EXC_SUPPRESSED)


def class_names(prog: Program) -> str:
    names = [*EXCEPTIONS, *prog.exceptions]
    cases = " ".join(f'if (error == {exception_code(prog, n)}) return "{prog.class_names.get(n, n)}";' for n in names)
    return f'static const char *tt_exception_class_name(tt_error error) {{ {cases} return "Exception"; }}'


def family_test(prog: Program, family: str) -> str:
    lines = {n: ancestors(n, prog.exceptions) for n in [*EXCEPTIONS, *prog.exceptions]}
    names = [n for n, line in lines.items() if family in line and "TimeoutError" not in line]
    return " || ".join(f"e->error == {exception_code(prog, n)}" for n in names)


def repr_function(prog: Program) -> str:
    objects = [n for n, c in prog.classes.items() if c.thrown]
    own = " ".join(
        f"if (e->error == {exception_code(prog, n)} && e->data) {{ tt_repr_{mangle(ClassT(n))}(e->data); return; }}"
        for n in objects
    )
    return (
        f"static void tt_repr_exception(tt_exception *e) {{ {own} "
        "tt_out_text(tt_exception_class_name(e->error)); tt_out_char('('); "
        "if (e->key == TT_STR_KEY) tt_repr_str(&e->key_str); "
        f"else if ({CHAIN_KEYS}) tt_print_str(&e->text); "
        "else if (e->key != TT_NO_ARGS) tt_repr_str(&e->text); tt_out_char(')'); }"
    )


def args_function(prog: Program) -> str:
    m, ct = mangle(LIST), ctype(LIST)
    odd = " || ".join([CHAIN_KEYS, "e->data", *(family_test(prog, f) for f in FAMILIES)])
    return (
        f"static {ct} tt_exception_args(tt_exception *e, int line) {{ "
        f'if ({odd}) tt_panic("`args` of this exception is not one text, which `tuple[str, ...]` holds", line); '
        f"{ct} r = tt_new_{m}(1); if (e->key == TT_NO_ARGS) return r; "
        f"tt_push_{m}(&r, tt_copy_str(e->key == TT_STR_KEY ? &e->key_str : &e->text)); return r; }}"
    )


def notes_function() -> str:
    m, ct = mangle(LIST), ctype(LIST)
    missing = (
        "char msg[96]; snprintf(msg, sizeof msg, \"'%s' object has no attribute '__notes__'\", "
        f"tt_exception_class_name(e->error)); tt_raise(TT_ATTRIBUTE_ERROR, msg, line); return ({ct}){{0}};"
    )
    return (
        f"static {ct} tt_exception_notes(tt_exception *e, int line) {{ if (!e->notes) {{ {missing} }} "
        f"{ct} r = tt_new_{m}(e->notes_len); "
        f"for (int64_t i = 0; i < e->notes_len; i++) tt_push_{m}(&r, tt_copy_str(&e->notes[i])); return r; }}"
    )


def link_functions() -> list[str]:
    ct, m = ctype(OPTIONAL), mangle(OPTIONAL)
    return [
        f"static {ct} tt_exception_{name}(tt_exception *e) {{ "
        f"return e->{name} ? tt_some_{m}(tt_copy_exception(e->{name})) : ({ct}){{0}}; }}"
        for name in ("cause", "context")
    ]


def make_functions() -> list[str]:
    raised = (
        "static tt_exception tt_made(tt_suspended kept, tt_error error) "
        "{ tt_raised.error = error; tt_exception e = tt_take(); tt_release_chain(&e); tt_identify(&e); "
        "tt_close_end(kept); return e; }"
    )
    begun = (
        "static tt_suspended tt_made_begin(void) { tt_suspended kept = {tt_unwinding, tt_raised}; "
        "tt_raised = (tt_exception){0}; tt_unwinding = false; return kept; }"
    )
    text = (
        "static tt_exception tt_make_exception(tt_error error, tt_str *msg) { tt_exception e = {0}; e.error = error; "
        "tt_keep(&e.text, msg ? *msg : tt_no_str(), 0); e.key = msg ? TT_NO_KEY : TT_NO_ARGS; tt_identify(&e); "
        "return e; }"
    )
    keys = [
        f"static tt_exception tt_make_key_{name}(tt_error error, {'tt_str *' if t == STR else ctype(t) + ' '}k) "
        f"{{ tt_suspended kept = tt_made_begin(); tt_key_error_{name}(k, 0); return tt_made(kept, error); }}"
        for t, name in KEY_KINDS.items()
    ]
    return [raised, begun, text, *keys]


def exception_functions(prog: Program) -> list[str]:
    shown = [
        "static tt_str tt_exception_str(tt_exception *e) { if (e->shown) return e->shown(e->data); "
        'return e->key == TT_NO_ARGS ? tt_str_new("", 0) : tt_copy_str(&e->text); }',
        "static tt_str tt_str_cstr(const char *s) { return tt_str_new(s, (int64_t)strlen(s)); }",
        "static void tt_print_exception(tt_exception *e) { if (tt_unwinding) return; "
        "tt_str text = tt_exception_str(e); if (!tt_unwinding) tt_print_str(&text); tt_drop_str(&text); }",
        "static bool tt_eq_exception(tt_exception *a, tt_exception *b) { return a == b; }",
    ]
    return [
        *shown,
        class_names(prog),
        repr_function(prog),
        args_function(prog),
        notes_function(),
        *link_functions(),
        *make_functions(),
    ]


def make_call(prog: Program, error: str, arg: str | None, key: str | None) -> str:
    code = exception_code(prog, error)
    if arg is None:
        return f"tt_make_exception({code}, NULL)"
    if key is None:
        return f"tt_make_exception({code}, {arg})"
    return f"tt_make_key_{key}({code}, {arg})"
