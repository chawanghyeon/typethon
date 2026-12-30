from collections.abc import Mapping
from dataclasses import replace

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.error_codes import raised_test
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import passed, zero
from typethon.libraries.json.codec import Options, dropped, json_functions, read_into
from typethon.libraries.json.crossing import (
    FAILURE,
    FAILURE_DETAILS,
    HANDLERS,
    INFO_FIELD,
    INFO_HELD,
    INFO_KNOWN,
    Constraints,
    Crossing,
    Form,
    JsonUse,
    Model,
    ModelField,
    crossing,
    pydantic_version,
)
from typethon.libraries.json.dump_specs import definitions
from typethon.libraries.json.names import Labels, model_loader, writer
from typethon.libraries.json.stages import Stages
from typethon.libraries.re.matcher import REGEX
from typethon.middle.library import Emitted, Header, Part, Support
from typethon.middle.program import Program
from typethon.middle.typed_keys import ORDER
from typethon.middle.types import JSON_VALUE, JSONV, ClassT, Type

JSON = "json/json.h"
VALIDATE = "json/validate.h"
MODELS = "json/models.h"
TREE = "json/tree.h"
ANY, WRITE = "json/any.h", "json/json_write.h"
DETAILS = "json/details.h"
Hooks = dict[tuple[str, str], str]


def plain_model(prog: Program, name: str) -> Model:
    cls = prog.classes[name]
    fields = [
        ModelField(f, t, cls.node, None, cls.defaults.get(f), cls.factories.get(f))
        for f, t in cls.fields.items()
        if not (cls.typed and f == ORDER)
    ]
    return Model(name, fields, cls.node, dataclass=True, typed=cls.typed)


def known_models(prog: Program, models: dict[str, Model]) -> dict[str, Model]:
    plain = {name: plain_model(prog, name) for name, cls in prog.classes.items() if not cls.thrown}
    return plain | models


def called(emitted: Emitted, name: str, argument: str) -> str:
    return f"{c_function(name)}({argument if emitted.lent(name, 1) else f'*{argument}'})"


def nested(prog: Program) -> str:
    held = f"&(({ctype(ClassT(FAILURE))} *)tt_raised.data)->f_{FAILURE_DETAILS}"
    return f"if (tt_raised.data && ({raised_test(prog, (FAILURE,))})) return tt_model_unfold(e, loc, {held});"


def rejected(prog: Program, detailed: bool) -> str:
    tests = [
        f'if ({raised_test(prog, (base,))}) return tt_model_reject(e, "{kind}", "{prefix}", loc, node);'
        for base, prefix, kind in HANDLERS
    ]
    params = "tt_errors *e, const tt_loc *loc, tt_json *node"
    first = [nested(prog)] if detailed else []
    return f"static bool tt_model_raised({params}) {{ {' '.join([*first, *tests])} return false; }}"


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
            if kind == "after" and field in model.staged:
                continue
            table[name, field] = f"tt_model_{kind}_{mangle(ClassT(name))}_{field}"
            defs.append(field_hook(emitted, model, field, names, table[name, field]))
    return table


def raw_hook(emitted: Emitted, model: Model, field: str, name: str, hook: str) -> str:
    ct = ctype(JSONV)
    prelude, call = validator_call(emitted, model, field, name)
    owner = f", {ctype(ClassT(model.name))} *self, const bool *got" if field else ""
    params = f"tt_json *node, tt_json_doc *doc, tt_errors *e, const tt_loc *loc, bool *objects{owner}"
    head = f"static tt_json *{hook}({params})"
    return (
        f"{head} {{ {'(void)self; (void)got; ' if field else ''}if (tt_unwinding) return NULL; "
        f"{ct} given = {{.f_$tree = tt_json_tree(node), .f_$objects = *objects && node->kind != TT_JSON_NULL}}; "
        f"{ct} *v = &given; {prelude}{ct} r = {call}; {dropped(JSONV, 'v') if emitted.lent(name, 1) else ''} "
        "if (tt_unwinding) { tt_model_raised(e, loc, node); return NULL; } "
        f"*objects = r.f_$objects; tt_json *made = tt_json_of_tree(&r.f_$tree, doc); {dropped(JSONV, '&r')} "
        "return made; }"
    )


def raw_hooks(emitted: Emitted, model: Model, field: str, names: list[str], defs: list[str]) -> tuple[str, ...]:
    head = f"tt_model_raw_{mangle(ClassT(model.name))}_{field}"
    made = {f"{head}_{k}": name for k, name in enumerate(names)}
    defs += [raw_hook(emitted, model, field, name, hook) for hook, name in made.items()]
    return tuple(made)


def field_stages(emitted: Emitted, model: Model, field: str, defs: list[str]) -> Stages:
    head = f"tt_model_after_{mangle(ClassT(model.name))}_{field}"
    after: list[tuple[str | Constraints, int]] = []
    for k, (step, stage) in enumerate(model.after_steps.get(field, [])):
        if isinstance(step, str):
            defs.append(field_hook(emitted, model, field, [step], f"{head}_{k}"))
        after.append((f"{head}_{k}" if isinstance(step, str) else step, stage))
    return Stages(raw_hooks(emitted, model, field, model.raw_validators.get(field, []), defs), tuple(after))


def hooks(emitted: Emitted, models: dict[str, Model]) -> tuple[Options, list[str]]:
    defs: list[str] = []
    befores = {name: m for name, m in models.items() if m.before_models}
    checks = {name: f"tt_model_check_{mangle(ClassT(name))}" for name, m in models.items() if m.model_validators}
    options = Options(
        enums=emitted.prog.enums,
        defaults={(name, f): c_function(func) for name, m in models.items() for f, func in m.default_functions.items()},
        field_hooks=hooked(emitted, models, "after", defs),
        before_hooks=hooked(emitted, models, "before", defs),
        computed={(name, c.name): c_function(c.func) for name, m in models.items() for c in m.computed},
        model_hooks=checks,
        stages={(n, f): field_stages(emitted, m, f, defs) for n, m in models.items() for f in m.staged},
        model_stages={n: raw_hooks(emitted, m, "", m.before_models, defs) for n, m in befores.items()},
    )
    return options, [*defs, *(model_hook(emitted, checks[name], models[name]) for name in checks)]


def dumps(t: Type, picks: bool) -> str:
    m, (param, value) = mangle(t), passed(t, "v")
    flags = "flags & INT64_C(0xffffffff)" if picks else "flags"
    select = "tt_dump_select(flags >> 32); " if picks else ""
    return (
        f"static tt_str tt_model_dumps_{m}({param}, int64_t flags, int64_t indent) {{ "
        f"tt_text out = {{0}}; tt_writing was = tt_writing_begin(); tt_dump_flags = {flags}; "
        f"tt_json_keep = (flags & TT_DUMP_PYTHON) != 0; {select}{writer(t)}(&out, {value}); tt_writing_set(&was); "
        "return tt_unwinding ? tt_jv_made(&out) : tt_model_shown(&out, indent); }"
    )


def loads(t: Type, title: str) -> str:
    ct, shown = ctype(t), c_string(title)[0]
    return (
        f"static {ct} {model_loader(t)}(tt_str *text, const tt_JsonTree *tree, bool objects, bool bytes, int line) {{ "
        f"{ct} r = {zero(t)}; "
        "tt_json_doc doc = {0}; tt_errors e = {0}; e.json_mode = true; e.held = e.kept = tree != NULL; "
        "e.objects = objects; e.line = line; "
        "tt_json *node = tree ? tt_json_of_tree(tree, &doc) : tt_json_parse(text, &doc) ? doc.root : NULL; "
        "if (!node) tt_errors_json_invalid(&e, &doc, bytes, NULL); "
        f"else if (!tt_unwinding) {{ {read_into(t, None, 'node, &r, &e, NULL')} }} "
        f"if (!tt_unwinding && e.count) tt_model_fail(&e, {shown}, line); "
        "tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )


def json_prelude(detailed: bool) -> list[Part]:
    defined = [f'#define TT_PYDANTIC "{pydantic_version()}"', *(["#define TT_ERROR_DETAILS 1"] if detailed else [])]
    return [*defined, Header(ANY), Header(JSON), Header(WRITE), Header(REGEX), Header(VALIDATE)]


def titled(t: Type, prog: Program, models: dict[str, Model], forms: Mapping[str, Form]) -> str:
    if not isinstance(t, ClassT):
        return Labels(prog.enums, models, forms).of(t)
    model = models.get(t.name)
    return (model.title if model is not None else None) or prog.shown_as.get(t.name, t.name)


def gathered(uses: list[JsonUse]) -> JsonUse:
    return JsonUse(
        written=tuple(t for use in uses for t in use.written),
        read=tuple(t for use in uses for t in use.read),
        dumped=tuple(dict.fromkeys(t for use in uses for t in use.dumped)),
        loaded=tuple({model_loader(t): t for use in uses for t in use.loaded}.values()),
        constrained=tuple(found for use in uses for found in use.constrained),
        lent=tuple(found for use in uses for found in use.lent),
    )


def crossed(emitted: Emitted, held: Crossing, use: JsonUse) -> list[Part]:
    prog, models = emitted.prog, known_models(emitted.prog, held.models)
    options, defs = hooks(emitted, held.models)
    options = replace(
        options,
        constrained=use.constrained,
        drops_defaults=held.drops_defaults,
        picks=bool(held.specs),
        forms=held.forms,
        lent=use.lent,
    )
    glue = [dumps(t, bool(held.specs)) for t in use.dumped] + [
        loads(t, titled(t, prog, models, held.forms)) for t in use.loaded
    ]
    details = [Header(DETAILS)] if held.detailed else []
    helpers = [
        Header(MODELS),
        Header(TREE),
        *details,
        *held.parts(),
        *definitions(held.specs),
        rejected(prog, held.detailed),
        *defs,
    ]
    return [*json_prelude(held.detailed), *helpers, *json_functions([*use.written, *use.read], models, options), *glue]


def support(emitted: Emitted) -> Support:
    held, uses = crossing(emitted.prog), [ask for ask in emitted.asked if isinstance(ask, JsonUse)]
    if not (held.needed or JSON_VALUE in emitted.prog.classes or any(use != JsonUse() for use in uses)):
        return Support()
    return Support(crossed(emitted, held, gathered(uses)))
