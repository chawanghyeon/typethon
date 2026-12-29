from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.comparisons import class_order
from typethon.codegen.error_codes import exception_code
from typethon.codegen.shown import holds_text, shown_fields
from typethon.codegen.values import drop, owner_functions
from typethon.middle.exceptions import ancestors
from typethon.middle.program import Func, Program
from typethon.middle.special import ARGS_FORM, ARGS_TEXT, method_of, reaches_itself, runs_user_code
from typethon.middle.types import BOOL, INT, ClassRules, ClassT, is_copy


def user_text(func: str) -> str:
    return (
        f"if (tt_unwinding) return; tt_text *was = tt_capture(NULL); tt_str s = {c_function(func)}(p); "
        "tt_capture(was); if (!tt_unwinding) tt_print_str(&s); tt_drop_str(&s);"
    )


def exit_code(prog: Program, name: str, raised: str) -> str:
    if "SystemExit" not in ancestors(name, prog.exceptions):
        return ""
    if prog.classes[name].fields.get("code") in (INT, BOOL):
        return f"tt_exit_number(&{raised}, v.f_code); "
    return f"tt_exit_given(&{raised}, v.f_{ARGS_FORM}); "


def thrown_functions(prog: Program, name: str, user_str: Func | None) -> list[str]:
    m, ct = mangle(ClassT(name)), ctype(ClassT(name))
    code, shown = exception_code(prog, name), f"tt_shown_{m}" if user_str else "NULL"
    reader = (
        f"static tt_str tt_shown_{m}(void *p) {{ tt_text *was = tt_capture(NULL); "
        f"tt_str s = {c_function(user_str.name)}(p); tt_capture(was); return s; }}"
        if user_str
        else ""
    )
    finalized = runs_user_code(prog.funcs, prog.classes, ClassT(name), ("__del__",))
    shared = "if (!tt_copies_objects) return tt_hold_again(p); " if finalized else ""
    return [
        *filter(None, [reader]),
        f"static void tt_forget_{m}(void *p) {{ if (tt_let_go(p)) {{ tt_drop_{m}(p); tt_free_held(p); }} }}",
        f"static void *tt_clone_{m}(void *p) {{ {shared}{ct} v = tt_copy_{m}(p); return tt_hold(&v, sizeof v); }}",
        f"static void tt_throw_{m}({ct} v, int line) {{ if (tt_unwinding) {{ tt_drop_{m}(&v); return; }} "
        f"tt_raise_str({code}, v.f_$args_text, line); {exit_code(prog, name, 'tt_raised')}"
        "tt_raised.data = tt_hold(&v, sizeof v); "
        f"tt_raised.drop = tt_forget_{m}; tt_raised.clone = tt_clone_{m}; tt_raised.shown = {shown}; }}",
        f"static tt_exception tt_exception_made_{m}({ct} v, int line) {{ tt_exception e = {{0}}; "
        f"tt_keep(&e.text, v.f_$args_text, line); e.error = {code}; e.line = line; {exit_code(prog, name, 'e')}"
        f"e.data = tt_hold(&v, sizeof v); e.drop = tt_forget_{m}; e.clone = tt_clone_{m}; e.shown = {shown}; "
        "tt_identify(&e); return e; }",
        f"static tt_exception tt_exception_of_{m}({ct} *p, int line) {{ "
        f"return tt_exception_made_{m}(tt_copy_{m}(p), line); }}",
    ]


def class_shown(prog: Program, name: str) -> list[str]:
    c = prog.classes[name]
    t, m, ct = ClassT(name), mangle(ClassT(name)), ctype(ClassT(name))
    user_repr, user_str = method_of(prog.funcs, name, "__repr__"), method_of(prog.funcs, name, "__str__")
    fields = [(fn, ft, f"&p->f_{fn}") for fn, ft in c.fields.items() if fn not in c.unshown and holds_text(ft)]
    written = prog.class_names.get(name, name.partition("[")[0])
    if c.thrown:
        shown = f'tt_out_text("{written}"); tt_repr_args(&p->f_{ARGS_TEXT}, &p->f_{ARGS_FORM});'
        text = "tt_print_str(&p->f_$args_text);"
    else:
        shown, text = shown_fields(written, fields), f"tt_repr_{mangle(t)}(p);"
    shown = user_text(user_repr.name) if user_repr else shown
    text = user_text(user_str.name) if user_str else text
    guard = "if (tt_too_deep()) return; " if reaches_itself(prog.classes, name) else ""
    return [
        f"static void tt_repr_{m}({ct} *p) {{ (void)p; {guard}{shown} }}",
        f"static void tt_print_{m}({ct} *p) {{ (void)p; {text} }}",
        *(thrown_functions(prog, name, user_str) if c.thrown else []),
    ]


def finalizer(prog: Program, name: str) -> str:
    final = method_of(prog.funcs, name, "__del__")
    if final is None:
        return ""
    ended = f"tt_suspended was = tt_made_begin(); {c_function(final.name)}(p); tt_close_end(was);"
    return f"if (!tt_never_made) {{ {ended} }} "


def class_functions(prog: Program) -> list[str]:
    defs: list[str] = []
    for name in prog.class_order:
        c = prog.classes[name]
        t = ClassT(name)
        owned = [(fn, ft) for fn, ft in c.fields.items() if not is_copy(ft)]
        drops = " ".join(drop(ft, f"&p->f_{fn}") for fn, ft in owned)
        copies = " ".join(f"r.f_{fn} = tt_copy_{mangle(ft)}(&p->f_{fn});" for fn, ft in owned)
        number = prog.class_rules.get(name, ClassRules()).renumbered
        if number:
            copies = f"static int64_t made; r.f_{number} = -++made; {copies}"
        drops = f"(void)p; {finalizer(prog, name)}{drops}"
        if reaches_itself(prog.classes, name):
            m = mangle(t)
            defs.append(f"static void tt_late_{m}(void *p) {{ tt_drop_{m}(p); }}")
            drops = f"if (tt_drop_later(p, sizeof *p, tt_late_{m})) return; tt_drop_depth++; {drops} tt_drop_end();"
            copies = f"if (tt_too_deep()) return ({ctype(t)}){{0}}; {copies}"
        defs += owner_functions(t, drops, copies)
        defs += class_shown(prog, name)
        defs += class_order(prog, name)
    return defs
