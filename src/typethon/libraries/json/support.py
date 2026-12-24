from dataclasses import replace

from typethon.codegen.c_types import c_function, ctype, mangle, raised_test, zero
from typethon.codegen.headers import header
from typethon.codegen.intrinsics import c_string
from typethon.libraries.json.codec import Options, dropped, json_functions, read_into
from typethon.libraries.json.crossing import (
    HANDLERS,
    INFO_FIELD,
    INFO_HELD,
    INFO_KNOWN,
    Crossing,
    JsonUse,
    Model,
    ModelField,
    crossing,
    pydantic_version,
)
from typethon.libraries.json.names import label, model_loader, writer
from typethon.libraries.re.matcher import REGEX
from typethon.middle.library import Emitted, Support
from typethon.middle.program import Program
from typethon.middle.types import JSON_VALUE, ClassT, Type

JSON = "json/json.h"
VALIDATE = "json/validate.h"
MODELS = "json/models.h"
DETAILS = "json/details.h"
Hooks = dict[tuple[str, str], str]


def plain_model(prog: Program, name: str) -> Model:
    cls = prog.classes[name]
    fields = [
        ModelField(f, t, cls.node, None, cls.defaults.get(f), cls.factories.get(f)) for f, t in cls.fields.items()
    ]
    return Model(name, fields, cls.node, dataclass=True)


def known_models(prog: Program, models: dict[str, Model]) -> dict[str, Model]:
    plain = {name: plain_model(prog, name) for name, cls in prog.classes.items() if not cls.thrown}
    return plain | models


def called(emitted: Emitted, name: str, argument: str) -> str:
    return f"{c_function(name)}({argument if emitted.lent(name, 1) else f'*{argument}'})"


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


def validator_call(emitted: Emitted, model: Model, field: str, name: str) -> tuple[str, str]:
    func, order = emitted.prog.funcs[name], [f.name for f in model.fields]
    prelude, args = "", ["v" if emitted.lent(name, 1) else "own"]
    if args == ["own"]:
        prelude = f"{ctype(func.ret)} own = *v; memset(v, 0, sizeof *v); "
    for i, p in enumerate(func.params[1:], 2):
        if p.name == INFO_FIELD:
            literal, n = c_string(field)
            prelude, held = f"{prelude}tt_str nm = tt_str_view({literal}, {n}); ", "nm"
        elif p.name.startswith(INFO_KNOWN):
            held = f"got[{order.index(p.name.removeprefix(INFO_KNOWN))}]"
        else:
            held = f"self->f_{p.name.removeprefix(INFO_HELD)}"
        args.append(("&" if emitted.lent(name, i) else "") + held)
    return prelude, f"{c_function(name)}({', '.join(args)})"


def field_hook(emitted: Emitted, model: Model, field: str, names: list[str], hook: str) -> str:
    t = emitted.prog.funcs[names[0]].ret
    ct = ctype(t)
    steps = []
    for name in names:
        prelude, call = validator_call(emitted, model, field, name)
        replaced = dropped(t, "v") if emitted.lent(name, 1) else ""
        steps.append(f"{{ {prelude}{checked(f'{ct} r = {call}')} {replaced} *v = r; }}")
    return hook_def(hook, ct, steps, ctype(ClassT(model.name)))


def model_hook(emitted: Emitted, hook: str, model: Model) -> str:
    calls = [checked(called(emitted, name, "v")) for name in model.model_validators]
    return hook_def(hook, ctype(ClassT(model.name)), calls)


def hooked(emitted: Emitted, models: dict[str, Model], kind: str, defs: list[str]) -> Hooks:
    table: Hooks = {}
    for name, model in models.items():
        found = model.before_validators if kind == "before" else model.field_validators
        for field, names in found.items():
            table[name, field] = f"tt_model_{kind}_{mangle(ClassT(name))}_{field}"
            defs.append(field_hook(emitted, model, field, names, table[name, field]))
    return table


def hooks(emitted: Emitted, models: dict[str, Model]) -> tuple[Options, list[str]]:
    defs: list[str] = []
    checks = {name: f"tt_model_check_{mangle(ClassT(name))}" for name, m in models.items() if m.model_validators}
    options = Options(
        enums=emitted.prog.enums,
        defaults={(name, f): c_function(func) for name, m in models.items() for f, func in m.default_functions.items()},
        field_hooks=hooked(emitted, models, "after", defs),
        before_hooks=hooked(emitted, models, "before", defs),
        computed={(name, c.name): c_function(c.func) for name, m in models.items() for c in m.computed},
        model_hooks=checks,
    )
    return options, [*defs, *(model_hook(emitted, checks[name], models[name]) for name in checks)]


def dumps(t: Type, picks: bool) -> str:
    m = mangle(t)
    flags = "flags & INT64_C(0xffffffff)" if picks else "flags"
    select = "tt_dump_select(flags >> 32); " if picks else ""
    return (
        f"static tt_str tt_model_dumps_{m}({ctype(t)} *v, int64_t flags, int64_t indent) {{ "
        f"tt_text out = {{0}}; tt_writing was = tt_writing_begin(); tt_dump_flags = {flags}; "
        f"tt_json_keep = (flags & TT_DUMP_PYTHON) != 0; {select}{writer(t)}(&out, v); tt_writing_set(&was); "
        "return tt_unwinding ? tt_jv_made(&out) : tt_model_shown(&out, indent); }"
    )


def loads(t: Type, title: str) -> str:
    ct, shown = ctype(t), c_string(title)[0]
    return (
        f"static {ct} {model_loader(t)}(tt_str *text, bool held, int line) {{ {ct} r = {zero(t)}; "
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


def titled(t: Type, prog: Program, models: dict[str, Model]) -> str:
    if not isinstance(t, ClassT):
        return label(t)
    model = models.get(t.name)
    return (model.title if model is not None else None) or prog.shown_as.get(t.name, t.name)


def gathered(uses: list[JsonUse]) -> JsonUse:
    return JsonUse(
        written=tuple(t for use in uses for t in use.written),
        read=tuple(t for use in uses for t in use.read),
        dumped=tuple(dict.fromkeys(t for use in uses for t in use.dumped)),
        loaded=tuple({model_loader(t): t for use in uses for t in use.loaded}.values()),
        constrained=tuple(found for use in uses for found in use.constrained),
        subsets=tuple(found for use in uses for found in use.subsets),
    )


def crossed(emitted: Emitted, held: Crossing, use: JsonUse) -> list[str]:
    prog, models = emitted.prog, known_models(emitted.prog, held.models)
    options, defs = hooks(emitted, held.models)
    options = replace(
        options,
        constrained=use.constrained,
        subsets=use.subsets,
        drops_defaults=held.drops_defaults,
        picks=held.picks,
        forms=held.forms,
    )
    glue = [dumps(t, held.picks) for t in use.dumped] + [loads(t, titled(t, prog, models)) for t in use.loaded]
    details = [header(DETAILS)] if held.detailed else []
    helpers = [header(MODELS), *details, *held.parts(), rejected(prog), *defs]
    return [*json_prelude(held.detailed), *helpers, *json_functions([*use.written, *use.read], models, options), *glue]


def support(emitted: Emitted) -> Support:
    held, uses = crossing(emitted.prog), [ask for ask in emitted.asked if isinstance(ask, JsonUse)]
    if not (held.needed or JSON_VALUE in emitted.prog.classes or any(use != JsonUse() for use in uses)):
        return Support()
    return Support(crossed(emitted, held, gathered(uses)))
