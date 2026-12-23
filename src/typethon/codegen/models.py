from dataclasses import replace

from typethon.codegen.c_types import c_function, ctype, mangle, raised_test, zero
from typethon.codegen.dump_specs import definitions
from typethon.codegen.email import email_definitions
from typethon.codegen.headers import DETAILS, HTTP, JSON, MODELS, REGEX, SEND, VALIDATE, WEB, WEBURL, header
from typethon.codegen.intrinsics import c_string
from typethon.codegen.json import Options, dropped, json_functions, read_into
from typethon.codegen.json_names import label, writer
from typethon.codegen.web import crossing
from typethon.codegen.web_files import mime_function
from typethon.middle.program import Intrinsic, Program
from typethon.middle.types import JSON_VALUE, NUMBER, WIDENED, ClassT, Type
from typethon.middle.url_types import is_url
from typethon.middle.web_model import (
    HANDLERS,
    INFO_FIELD,
    INFO_HELD,
    INFO_KNOWN,
    Model,
    ModelField,
    parametrized,
    pydantic_version,
)
from typethon.mir.body import Body, Call, Copy, Move, place_type

Hooks = dict[tuple[str, str], str]


def plain_model(prog: Program, name: str) -> Model:
    cls = prog.classes[name]
    fields = [
        ModelField(f, t, cls.node, None, cls.defaults.get(f), cls.factories.get(f)) for f, t in cls.fields.items()
    ]
    return Model(name, fields, cls.node, dataclass=True)


def known_models(prog: Program) -> dict[str, Model]:
    plain = {name: plain_model(prog, name) for name, cls in prog.classes.items() if not cls.thrown}
    return plain | prog.models


def called(bodies: dict[str, Body], name: str, argument: str) -> str:
    lent = bodies[name].locals[1].ref is not None
    return f"{c_function(name)}({argument if lent else f'*{argument}'})"


def rejected(prog: Program) -> str:
    tests = [
        f'if ({raised_test(prog, (base,))}) return tt_model_reject(e, "{kind}", "{prefix}", loc, node);'
        for base, prefix, kind in HANDLERS
    ]
    params = "tt_errors *e, const tt_loc *loc, tt_json *node"
    return f"static bool tt_model_raised({params}) {{ {' '.join(tests)} return false; }}"


def hook_def(hook: str, ct: str, steps: list[str], model: str = "") -> str:
    owner = f", {model} *self, const bool *got" if model else ""
    head = f"static bool {hook}({ct} *v, tt_errors *e, const tt_loc *loc, tt_json *node{owner})"
    start = f"{'(void)self; (void)got; ' if model else ''}if (tt_unwinding) return false;"
    return f"{head} {{ {start} {' '.join(steps)} return true; }}"


def checked(call: str) -> str:
    return f"{call}; if (tt_unwinding) return tt_model_raised(e, loc, node);"


def validator_call(prog: Program, bodies: dict[str, Body], name: str, at: tuple[str, str]) -> tuple[str, str]:
    body, order = bodies[name], [f.name for f in prog.models[at[0]].fields]
    prelude, args = "", ["v" if body.locals[1].ref is not None else "own"]
    if args == ["own"]:
        prelude = f"{ctype(prog.funcs[name].ret)} own = *v; memset(v, 0, sizeof *v); "
    for i, p in enumerate(prog.funcs[name].params[1:], 2):
        if p.name == INFO_FIELD:
            literal, n = c_string(at[1])
            prelude, held = f"{prelude}tt_str nm = tt_str_view({literal}, {n}); ", "nm"
        elif p.name.startswith(INFO_KNOWN):
            held = f"got[{order.index(p.name.removeprefix(INFO_KNOWN))}]"
        else:
            held = f"self->f_{p.name.removeprefix(INFO_HELD)}"
        args.append(("&" if body.locals[i].ref is not None else "") + held)
    return prelude, f"{c_function(name)}({', '.join(args)})"


def field_hook(prog: Program, bodies: dict[str, Body], hook: str, names: list[str], at: tuple[str, str]) -> str:
    t = prog.funcs[names[0]].ret
    ct = ctype(t)
    steps = []
    for name in names:
        prelude, call = validator_call(prog, bodies, name, at)
        steps.append(f"{{ {prelude}{checked(f'{ct} r = {call}')} {replaced(bodies, name, t)} *v = r; }}")
    return hook_def(hook, ct, steps, ctype(ClassT(at[0])))


def replaced(bodies: dict[str, Body], name: str, t: Type) -> str:
    return dropped(t, "v") if bodies[name].locals[1].ref is not None else ""


def model_hook(bodies: dict[str, Body], hook: str, model: Model) -> str:
    calls = [checked(called(bodies, name, "v")) for name in model.model_validators]
    return hook_def(hook, ctype(ClassT(model.name)), calls)


def hooked(prog: Program, bodies: dict[str, Body], models: dict[str, Model], kind: str, defs: list[str]) -> Hooks:
    table: Hooks = {}
    for name, model in models.items():
        found = model.before_validators if kind == "before" else model.field_validators
        for field, names in found.items():
            table[name, field] = f"tt_model_{kind}_{mangle(ClassT(name))}_{field}"
            defs.append(field_hook(prog, bodies, table[name, field], names, (name, field)))
    return table


def hooks(prog: Program, bodies: dict[str, Body], models: dict[str, Model]) -> tuple[Options, list[str]]:
    defs: list[str] = []
    checks = {name: f"tt_model_check_{mangle(ClassT(name))}" for name, m in models.items() if m.model_validators}
    options = Options(
        enums=prog.enums,
        defaults={(name, f): c_function(func) for name, m in models.items() for f, func in m.default_functions.items()},
        field_hooks=hooked(prog, bodies, models, "after", defs),
        before_hooks=hooked(prog, bodies, models, "before", defs),
        computed={(name, c.name): c_function(c.func) for name, m in models.items() for c in m.computed},
        model_hooks=checks,
    )
    return options, [*defs, *(model_hook(bodies, checks[name], models[name]) for name in checks)]


def dumps(t: Type, specs: bool) -> str:
    m = mangle(t)
    flags = "flags & INT64_C(0xffffffff)" if specs else "flags"
    select = "tt_dump_select(flags >> 32); " if specs else ""
    return (
        f"static tt_str tt_model_dumps_{m}({ctype(t)} *v, int64_t flags, int64_t indent) {{ "
        f"tt_text out = {{0}}; tt_writing was = tt_writing_begin(); tt_dump_flags = {flags}; "
        f"tt_json_keep = (flags & TT_DUMP_PYTHON) != 0; {select}{writer(t)}(&out, v); tt_writing_set(&was); "
        "return tt_unwinding ? tt_jv_made(&out) : tt_model_shown(&out, indent); }"
    )


def loads(t: Type, title: str) -> str:
    m, ct, shown = mangle(t), ctype(t), c_string(title)[0]
    return (
        f"static {ct} tt_model_loads_{m}(tt_str *text, bool held, int line) {{ {ct} r = {zero(t)}; "
        "tt_json_doc doc = {0}; tt_errors e = {0}; e.json_mode = true; e.held = held; "
        "tt_json *node = held ? tt_jv(text, &doc, line) : tt_json_parse(text, &doc) ? doc.root : NULL; "
        "if (!node) tt_errors_json_invalid(&e, &doc, NULL); "
        f"else if (!tt_unwinding) {{ {read_into(t, None, 'node, &r, &e, NULL')} }} "
        f"if (!tt_unwinding && e.count) tt_model_fail(&e, {shown}, line); "
        "tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )


def json_prelude(detailed: bool) -> list[str]:
    defined = [f'#define TT_PYDANTIC "{pydantic_version()}"', *(["#define TT_ERROR_DETAILS 1"] if detailed else [])]
    return [*defined, header(JSON), header(REGEX), header(VALIDATE)]


def keeps_details(prog: Program) -> bool:
    error = prog.classes.get("ValidationError")
    return error is not None and error.thrown and "model_details" in error.fields


def json_calls(prog: Program, bodies: list[Body]) -> tuple[list[Type], list[Type]]:
    fields = prog.fields()
    written: dict[Type, None] = {}
    read: dict[Type, None] = {}
    for body in bodies:
        for term in (block.terminator for block in body.blocks):
            if isinstance(term, Call) and term.callee is Intrinsic.MODEL_DUMPS:
                lent = term.args[0]
                assert isinstance(lent, Copy | Move)
                written[place_type(body, lent.place, fields)] = None
            if isinstance(term, Call) and term.callee is Intrinsic.MODEL_LOADS and term.destination is not None:
                read[place_type(body, term.destination, fields)] = None
    return list(written), list(read)


def titled(t: Type, models: dict[str, Model]) -> str:
    if not isinstance(t, ClassT):
        return label(t)
    model = models.get(t.name)
    return t.name if model is None else model.title or parametrized(t.name)


def model_functions(prog: Program, bodies: list[Body]) -> list[str]:
    written, read = json_calls(prog, bodies)
    web = crossing(prog)
    urls = any(is_url(ClassT(name)) for name in prog.classes)
    crossed = any(site.kind not in (WIDENED, NUMBER) for site in prog.web_sites)
    if not (written or read or prog.web is not None or crossed or JSON_VALUE in prog.classes or urls or prog.email):
        return web.glue
    models = known_models(prog)
    options, defs = hooks(prog, {body.name: body for body in bodies}, prog.models)
    glue = [dumps(t, bool(prog.dump_specs)) for t in written]
    glue += [loads(t, titled(t, models)) for t in dict.fromkeys([*read, *web.loaded])]
    detailed = keeps_details(prog)
    puny = [*([header(DETAILS)] if detailed else []), *([header(WEBURL)] if urls or prog.email else [])]
    helpers = [header(MODELS), *puny, *(email_definitions() if prog.email else []), rejected(prog), *defs]
    helpers += definitions(prog.dump_specs)
    if prog.web is not None:
        helpers += list(map(header, (*HTTP, *WEB, *([SEND] if prog.web.files else []))))
    types = [*written, *read, *web.written, *web.read]
    options = replace(
        options,
        constrained=tuple(web.constrained),
        subsets=tuple(web.subsets),
        drops_defaults=prog.drops_defaults,
        specs=bool(prog.dump_specs),
    )
    mime = [mime_function()] if prog.web is not None and prog.web.files else []
    return [*json_prelude(detailed), *helpers, *json_functions(types, models, options), *glue, *web.glue, *mime]
