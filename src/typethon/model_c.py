from dataclasses import replace

from typethon.c_types import c_function, ctype, mangle, raised_test
from typethon.dump_specs import definitions
from typethon.headers import HTTP, MODELS, SEND, WEB, WEBURL, header
from typethon.json_c import Options, dropped, json_functions, json_prelude, label, loads, writer
from typethon.mir import Body, Call, Copy, Move, place_type
from typethon.program import Intrinsic, Program
from typethon.types import JSON_VALUE, ClassT, Type
from typethon.url_types import is_url
from typethon.web_c import crossing
from typethon.web_files import mime_function
from typethon.web_model import HANDLERS, Model, ModelField

Hooks = dict[tuple[str, str], str]


def plain_model(prog: Program, name: str) -> Model:
    cls = prog.classes[name]
    fields = [
        ModelField(f, t, cls.node, None, cls.defaults.get(f), cls.factories.get(f)) for f, t in cls.fields.items()
    ]
    return Model(name, fields, cls.node, dataclass=True)


def known_models(prog: Program) -> dict[str, Model]:
    plain = {name: plain_model(prog, name) for name, cls in prog.classes.items() if cls.dataclass}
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


def hook_def(hook: str, ct: str, steps: list[str]) -> str:
    head = f"static bool {hook}({ct} *v, tt_errors *e, const tt_loc *loc, tt_json *node)"
    return f"{head} {{ {' '.join(steps)} return true; }}"


def checked(call: str) -> str:
    return f"{call}; if (tt_unwinding) return tt_model_raised(e, loc, node);"


def field_hook(prog: Program, bodies: dict[str, Body], hook: str, names: list[str]) -> str:
    t = prog.funcs[names[0]].ret
    ct = ctype(t)
    calls = [(checked(f"{ct} r = {called(bodies, name, 'v')}"), replaced(bodies, name, t)) for name in names]
    return hook_def(hook, ct, [f"{{ {call} {old} *v = r; }}" for call, old in calls])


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
            defs.append(field_hook(prog, bodies, table[name, field], names))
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
    done = "tt_dump_inc = tt_dump_exc = NULL; " if specs else ""
    return (
        f"static tt_str tt_model_dumps_{m}({ctype(t)} *v, int64_t flags, int64_t indent) {{ "
        f"tt_text out = {{0}}; tt_dump_flags = {flags}; {select}{writer(t)}(&out, v); "
        f"tt_dump_flags = 0; {done}return tt_model_shown(&out, indent); }}"
    )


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
    return t.name if model is None else model.title or t.name


def model_functions(prog: Program, bodies: list[Body]) -> list[str]:
    written, read = json_calls(prog, bodies)
    web = crossing(prog)
    urls = any(is_url(ClassT(name)) for name in prog.classes)
    if not (written or read or prog.web is not None or prog.web_sites or JSON_VALUE in prog.classes or urls):
        return []
    models = known_models(prog)
    options, defs = hooks(prog, {body.name: body for body in bodies}, prog.models)
    glue = [dumps(t, bool(prog.dump_specs)) for t in written]
    glue += [loads(t, titled(t, models)) for t in dict.fromkeys([*read, *web.loaded])]
    helpers = [header(MODELS), *([header(WEBURL)] if urls else []), rejected(prog), *defs]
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
    return [*json_prelude(), *helpers, *json_functions(types, models, options), *glue, *web.glue, *mime]
