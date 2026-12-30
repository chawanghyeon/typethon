from collections.abc import Callable

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.error_codes import exception_code
from typethon.codegen.values import held_as
from typethon.middle.exceptions import ancestors
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import CText, DerivedCall
from typethon.middle.program import Program
from typethon.middle.types import (
    BOOL,
    EXCEPTION,
    EXIT_CODE,
    GROUP_CLOSE,
    GROUP_HALF,
    GROUP_KEEP,
    GROUP_MADE,
    GROUP_OPEN,
    GROUP_TAKE,
    INT,
    STR,
    ClassT,
    ListT,
    OptT,
    UnionT,
)

LIST = ListT(STR)
OPTIONAL = OptT(EXCEPTION)
PARTS = ListT(EXCEPTION)
FAMILIES = ("OSError", "UnicodeError")
KEY_KINDS = {INT: "int", BOOL: "bool", STR: "str"}
CHAIN_KEYS = "e->key == TT_INT_KEY || e->key == TT_BOOL_KEY || e->key == TT_TUPLE_KEY"
HAS_PATH = "e->key == TT_PATH_KEY"
HAS_ERRNO = f"(e->key == TT_ERRNO_KEY || {HAS_PATH})"
OS_FIELDS = {
    "errno": (INT, HAS_ERRNO, "e->key_int"),
    "strerror": (STR, HAS_ERRNO, "tt_errno_reason(e)"),
    "filename": (STR, HAS_PATH, "tt_copy_str(&e->key_str)"),
}

CODEC_ERRORS = ("UnicodeDecodeError", "UnicodeEncodeError")
CODEC_FIELDS = {
    "start": (INT, "found.start"),
    "end": (INT, "found.end"),
    "reason": (STR, "tt_copy_str(&found.reason)"),
    "encoding": (STR, "tt_copy_str(&found.encoding)"),
}

EXCEPTION_RENDERS: dict[Intrinsic, str] = {
    Intrinsic.EXC_ARGS: "tt_exception_args({0}, {line})",
    Intrinsic.EXC_NOTES: "tt_exception_notes({0}, {line})",
    Intrinsic.EXC_NOTED: "(({0})->notes_len > 0)",
    Intrinsic.EXC_CAUSE: "tt_exception_cause({0})",
    Intrinsic.EXC_CONTEXT: "tt_exception_context({0})",
    Intrinsic.EXC_SUPPRESSED: "(({0})->suppress)",
    Intrinsic.EXC_ERRNO: "tt_exception_errno({0}, {line})",
    Intrinsic.EXC_STRERROR: "tt_exception_strerror({0}, {line})",
    Intrinsic.EXC_FILENAME: "tt_exception_filename({0}, {line})",
    Intrinsic.EXC_START: "tt_exception_start({0}, {line})",
    Intrinsic.EXC_END: "tt_exception_end({0}, {line})",
    Intrinsic.EXC_REASON: "tt_exception_reason({0}, {line})",
    Intrinsic.EXC_ENCODING: "tt_exception_encoding({0}, {line})",
    Intrinsic.EXC_CODE: "tt_exception_code({0}, {line})",
    Intrinsic.EXC_MESSAGE: "tt_exception_message({0}, {line})",
    Intrinsic.EXC_PARTS: "tt_exception_parts({0}, {line})",
    Intrinsic.ADD_NOTE: "tt_exception_add_note({0}, {1})",
    Intrinsic.EXC_OF: "tt_exception_of_{m}({0}, {line})",
    Intrinsic.EXC_MADE: "tt_exception_made_{m}({0}, {line})",
    Intrinsic.EXC_HELD: "tt_copy_exception({0})",
    Intrinsic.UNHANDLE: "tt_unhandled({0})",
}
TRACKED = (Intrinsic.EXC_CONTEXT, Intrinsic.EXC_SUPPRESSED)


def class_names(prog: Program) -> str:
    names = prog.exceptions.every()
    cases = " ".join(f'if (error == {exception_code(prog, n)}) return "{prog.class_names.get(n, n)}";' for n in names)
    return f'static const char *tt_exception_class_name(tt_error error) {{ {cases} return "Exception"; }}'


def family_test(prog: Program, family: str, timeouts: bool = False) -> str:
    lines = {n: ancestors(n, prog.exceptions) for n in prog.exceptions.every()}
    names = [n for n, line in lines.items() if family in line and (timeouts or "TimeoutError" not in line)]
    return " || ".join(f"e->error == {exception_code(prog, n)}" for n in names)


def repr_function(prog: Program) -> str:
    objects = [n for n, c in prog.classes.items() if c.thrown]
    own = " ".join(
        f"if (e->error == {exception_code(prog, n)} && e->data) {{ tt_repr_{mangle(ClassT(n))}(e->data); return; }}"
        for n in objects
    )
    return (
        f"static void tt_repr_exception(tt_exception *e) {{ {own} if (TT_REPR_OUTSIDE(e)) return; "
        "tt_out_text(tt_exception_class_name(e->error)); tt_out_char('('); "
        "if (e->key == TT_GROUP_KEY) { tt_repr_group(e); return; } "
        "if (e->key == TT_STR_KEY) tt_repr_str(&e->key_str); "
        f"else if {HAS_ERRNO} {{ tt_str why = tt_errno_reason(e); tt_print_int(e->key_int); "
        'tt_out_text(", "); tt_repr_str(&why); tt_drop_str(&why); } '
        f"else if ({CHAIN_KEYS}) tt_print_str(&e->text); "
        "else if (e->key != TT_NO_ARGS) tt_repr_str(&e->text); tt_out_char(')'); }"
    )


def args_function(prog: Program) -> str:
    m, ct = mangle(LIST), ctype(LIST)
    odd = " || ".join([CHAIN_KEYS, "e->data", "e->key == TT_GROUP_KEY", *(family_test(prog, f) for f in FAMILIES)])
    return (
        f"static {ct} tt_exception_args(tt_exception *e, int line) {{ "
        f"if ({odd}) {{ tt_raise_said(TT_NOT_IMPLEMENTED_ERROR, line, "
        '"`args` of this %s is not one text; read `str(e)`, the whole message", '
        f"tt_exception_class_name(e->error)); return ({ct}){{0}}; }} "
        f"{ct} r = tt_new_{m}(1); if (e->key == TT_NO_ARGS) return r; "
        f"tt_push_{m}(&r, tt_copy_str(e->key == TT_STR_KEY ? &e->key_str : &e->text)); return r; }}"
    )


def missing_attribute(name: str, ct: str, empty: str = "") -> str:
    return (
        f"tt_raise_said(TT_ATTRIBUTE_ERROR, line, \"'%s' object has no attribute '{name}'\", "
        "tt_exception_class_name(e->error)); "
        f"return {empty or f'({ct}){{0}}'};"
    )


def field_head(ct: str, name: str) -> str:
    return f"static {ct} tt_exception_{name}(tt_exception *e, int line)"


def os_functions(prog: Program) -> list[str]:
    family = family_test(prog, "OSError", timeouts=True)
    out = []
    for name, (t, held, value) in OS_FIELDS.items():
        ct, m = ctype(OptT(t)), mangle(OptT(t))
        out.append(
            f"{field_head(ct, name)} {{ if (!({family} || {HAS_ERRNO})) {{ {missing_attribute(name, ct)} }} "
            f"return {held} ? tt_some_{m}({value}) : ({ct}){{0}}; }}"
        )
    return out


def codec_functions(prog: Program) -> list[str]:
    family = " || ".join(family_test(prog, name) for name in CODEC_ERRORS)
    return [
        f"{field_head(ctype(t), name)} {{ tt_codec_error found = {{0}}; "
        f"if (!({family}) || !tt_codec_error_of(e, &found)) {{ {missing_attribute(name, ctype(t))} }} "
        f"return {value}; }}"
        for name, (t, value) in CODEC_FIELDS.items()
    ]


def code_function(prog: Program) -> str:
    held = EXIT_CODE.inner
    assert isinstance(held, UnionT)
    ct, m = ctype(EXIT_CODE), mangle(EXIT_CODE)
    unread = (
        'tt_raise(TT_NOT_IMPLEMENTED_ERROR, "`code` of an exception object with fields; read its fields", line); '
        f"return ({ct}){{0}};"
    )
    return (
        f"static {ct} tt_exception_code(tt_exception *e, int line) {{ "
        f"if (!({family_test(prog, 'SystemExit')})) {{ {missing_attribute('code', ct)} }} "
        f"if (e->data) {{ {unread} }} if (e->key == TT_NO_ARGS) return ({ct}){{0}}; "
        f"if (e->key == TT_INT_KEY) return tt_some_{m}({held_as(held, INT, 'e->key_int')}); "
        f"return tt_some_{m}({held_as(held, STR, 'tt_copy_str(&e->text)')}); }}"
    )


def notes_function() -> str:
    m, ct = mangle(LIST), ctype(LIST)
    missing = missing_attribute("__notes__", ct)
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


def group_functions() -> list[str]:
    ct, m, half, some = ctype(PARTS), mangle(PARTS), ctype(OPTIONAL), mangle(OPTIONAL)
    return [
        "static tt_str tt_exception_message(tt_exception *e, int line) { "
        f"if (!tt_is_group(e)) {{ {missing_attribute('message', 'tt_str', 'tt_no_str()')} }} "
        "return tt_copy_str(&e->key_str); }",
        f"static {ct} tt_exception_parts(tt_exception *e, int line) {{ "
        f"if (!tt_is_group(e)) {{ {missing_attribute('exceptions', ct)} }} {ct} r = tt_new_{m}(e->parts_len); "
        f"for (int64_t i = 0; i < e->parts_len; i++) tt_push_{m}(&r, tt_copy_exception(&e->parts[i])); return r; }}",
        "static void tt_repr_group(tt_exception *e) { tt_repr_str(&e->key_str); "
        "tt_out_text(\", \"); tt_out_char(e->key_int ? '(' : '['); "
        'for (int64_t i = 0; i < e->parts_len; i++) { if (i) tt_out_text(", "); '
        "tt_repr_exception(&e->parts[i]); } if (e->key_int && e->parts_len == 1) tt_out_char(','); "
        "tt_out_char(e->key_int ? ')' : ']'); tt_out_char(')'); }",
        f"static {half} tt_exception_half(tt_exception *e, tt_error_set errors, bool wanted, bool split, int line) {{ "
        f"if (!tt_is_group(e)) {{ if (split) {{ {missing_attribute('split', half)} }} "
        f"{missing_attribute('subgroup', half)} }} "
        "tt_exception part = {0}; tt_group_test test = {errors, NULL, 0}; "
        f"bool found = tt_group_part(e, test, wanted, &part); return found ? tt_some_{some}(part) : ({half}){{0}}; }}",
    ]


def exception_functions(prog: Program) -> list[str]:
    shown = [
        "static tt_str tt_exception_str(tt_exception *e) { if (e->shown) return e->shown(e->data); "
        'return e->key == TT_NO_ARGS ? tt_str_new("", 0) : tt_copy_str(&e->text); }',
        "static tt_str tt_str_cstr(const char *s) { return tt_fixed_str(s); }",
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
        code_function(prog),
        *os_functions(prog),
        *codec_functions(prog),
        *link_functions(),
        *make_functions(),
        *group_functions(),
    ]


def make_call(prog: Program, error: str, arg: str | None, key: str | None) -> str:
    code = exception_code(prog, error)
    if arg is None:
        return f"tt_make_exception({code}, NULL)"
    if key is None:
        return f"tt_make_exception({code}, {arg})"
    return f"tt_make_key_{key}({code}, {arg})"


def error_set(prog: Program, given: tuple[int, ...]) -> str:
    every = prog.exceptions.every()
    wanted = {every[i] for i in given}
    codes = [exception_code(prog, n) for n in every if wanted & set(ancestors(n, prog.exceptions))]
    return f"(tt_error_set){{(const tt_error[]){{{', '.join(codes)}}}, {len(codes)}}}"


def group_opened(call: DerivedCall) -> CText:
    return CText(f"tt_group_open({call.args[0]})")


def group_taken(call: DerivedCall) -> CText:
    return CText(f"tt_group_take({call.args[0]}, {error_set(call.prog, call.given)}, {call.line})")


def group_kept(call: DerivedCall) -> CText:
    return CText(f"tt_group_keep({call.args[0]}, {call.args[1]})")


def group_closed(call: DerivedCall) -> CText:
    return CText(f"tt_group_close({call.args[0]}, {call.line})")


def group_made(call: DerivedCall) -> CText:
    message, items = call.args
    base, as_tuple = call.given
    return CText(f"tt_group_made({base}, {message}, ({items})->data, ({items})->len, {as_tuple}, {call.line})")


def group_halved(call: DerivedCall) -> CText:
    wanted, split, *named = call.given
    errors = error_set(call.prog, tuple(named))
    return CText(f"tt_exception_half({call.args[0]}, {errors}, {wanted}, {split}, {call.line})")


GROUP_CALLS: dict[str, Callable[[DerivedCall], CText]] = {
    GROUP_OPEN: group_opened,
    GROUP_TAKE: group_taken,
    GROUP_KEEP: group_kept,
    GROUP_CLOSE: group_closed,
    GROUP_MADE: group_made,
    GROUP_HALF: group_halved,
}
