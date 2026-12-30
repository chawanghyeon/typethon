import ast
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import partial

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import beyond_limit
from typethon.codegen.values import passed, zero
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.fastapi.calls import RESPONSE
from typethon.libraries.fastapi.readers import (
    file_reader,
    group_of,
    holds_files,
    message_reader,
    model_given,
    model_reader,
    quoted,
    request_reader,
    value_given,
    value_reader,
)
from typethon.libraries.fastapi.web_model import (
    NON_STR,
    ORJSON,
    RUNTIME,
    UJSON,
    ParamKind,
    Read,
    RouteSpec,
    WebServer,
)
from typethon.libraries.json.codec import dropped, none_test, read_into
from typethon.libraries.json.crossing import JsonUse, crossing
from typethon.libraries.json.dump_specs import DumpSpec
from typethon.libraries.json.names import writer
from typethon.libraries.json.trees import TREE, writing
from typethon.libraries.pydantic.attributes import AttributeTrees
from typethon.libraries.pydantic.specs import ALL
from typethon.middle.library import CText, DerivedCall
from typethon.middle.limits import C_INT
from typethon.middle.program import DerivedFn, Program
from typethon.middle.types import (
    FLOAT,
    JSONV,
    NONE,
    STR,
    ClassT,
    DictT,
    ListT,
    OptT,
    TupleT,
    Type,
    UnionT,
    components,
    members_of,
    present,
    show,
)

STARTED = "static int64_t tt_web_serve(tt_str *given, int64_t port, bool info, bool access, int line)"
HTML = "text/html; charset=utf-8"
NAMES = 1
PYDANTIC, JSONABLE, FIELDED, LINE = "pydantic", "jsonable", "fielded", "line"
JSON_TYPE = "application/json"
TEXT_CLASSES = {"HTMLResponse": HTML, "PlainTextResponse": "text/plain; charset=utf-8", "Response": None}
STATUS = "v->f_$given_status"
SENT = (
    f"if (c->answered) tt_web_reset(c); c->response->status = {STATUS}.has ? (int){STATUS}.val : 200; "
    "c->direct = c->answered = true; c->live = v->f_$live && v->f_body.len == 0; "
    "tt_drop_bytes(&c->response->body); c->response->body = tt_bytes_new(v->f_body.ptr, v->f_body.len);"
)


def server_of(prog: Program) -> WebServer:
    server = prog.kept["fastapi"]
    assert isinstance(server, WebServer)
    return server


def named(kind: str, call: DerivedCall, *types: Type | None) -> str:
    return "_".join([kind, *map(str, call.given), *(mangle(t) for t in types if t is not None)])


def written_as(name: str, call: DerivedCall, text: str, json: JsonUse | None = None, made: Iterable[str] = ()) -> CText:
    c = f"tt_web_{name}({', '.join([*call.args, str(call.line)])})"
    return CText(c, (*made, text), asks=() if json is None else (json,))


def replied(status: int, media: str | None) -> str:
    return f"tt_web_reply(tt_web_of(request), {status}, {quoted(media)}, &out);"


def put(name: str, params: str, body: str) -> str:
    return f"static void tt_web_{name}(void *request, {params}int line) {{ (void)line; tt_text out = {{0}}; {body} }}"


def text_answer(name: str, spec: RouteSpec, media: str | None) -> str:
    reply = replied(spec.route.status_code, media)
    return put(name, "tt_str *v, ", f"tt_text_put(&out, v->ptr, (size_t)v->len); {reply}")


def sent_response(name: str, settled: str, skipped: str = "") -> str:
    header = "tt_web_header_text(c, &v->f_headers.f_$names.data[i], &v->f_headers.f_$values.data[i]);"
    params = f"void *request, {ctype(RESPONSE)} *v, int line"
    refused = f"if ({STATUS}.has && {beyond_limit(f'{STATUS}.val', C_INT, 'line')}) return; "
    return (
        f"static void tt_web_{name}({params}) {{ tt_web_ctx *c = tt_web_of(request); {skipped}{refused}{settled} "
        f"for (int64_t i = 0; i < v->f_headers.f_$names.len; i++) {header} }}"
    )


def note_fields(prog: Program, server: WebServer) -> None:
    held = crossing(prog).specs
    held += dict.fromkeys(s.flags.fields for s in server.specs if s.flags.fields is not None)


def reshaped(model: Type, made: str, final: str) -> str:
    fail = "tt_raise_str(TT_VALUE_ERROR, tt_str_view(e.data.ptr, (int64_t)e.data.len), line);"
    return (
        "bool objects = false; const tt_lent *lent = tt_lents; tt_json_doc doc = {0}; "
        f'tt_errors e = {{0}}; tt_loc at = {{NULL, "response", 0}}; {ctype(model)} r = {zero(model)}; '
        f"tt_writing answer = tt_writing_begin(); {TREE} made = {made}; if (!tt_unwinding) tt_tree_deep(&made, line); "
        "if (!tt_unwinding) { tt_json *node = tt_json_of_tree(&made, &doc); e.objects = objects; "
        f"{read_into(model, None, 'node, &r, &e, &at')} if (!ok && !tt_unwinding) {fail} }} "
        f"tt_writing_set(&answer); if (!tt_unwinding) {{ {final} }} {dropped(model, '&r')} "
        "tt_errors_drop(&e); tt_json_free(&doc); tt_drop_JsonTree(&made); tt_lent_back(lent);"
    )


@dataclass(frozen=True)
class Answer:
    name: str
    type: Type
    model: Type | None = None
    trees: AttributeTrees | None = None

    @property
    def shown(self) -> Type:
        return self.model or self.type

    @property
    def held(self) -> str:
        return passed(self.type, "v")[1] if self.model is None else "&r"

    def written(self, write: str) -> str:
        if self.model is not None and self.trees is not None:
            made = f"{self.trees.maker(self.type)}({passed(self.type, 'v')[1]}, &objects)"
            write = reshaped(self.model, made, write)
        return writing(write)


def answer_function(answer: Answer, spec: RouteSpec, specs: list[DumpSpec]) -> str:
    name, t = answer.name, answer.type
    status, kind = spec.route.status_code, spec.response_class
    if kind == "RedirectResponse" and t == STR:
        return put(name, "tt_str *v, ", f"(void)out; tt_web_moved(tt_web_of(request), {status}, v);")
    if kind in TEXT_CLASSES and t == STR:
        return text_answer(name, spec, TEXT_CLASSES[kind])
    made = f"{written_value(answer, spec, specs)} if (tt_unwinding) {{ tt_free(out.ptr); return; }}"
    return put(name, f"{passed(t, 'v')[0]}, ", f"{made} {replied(status, JSON_TYPE)}")


def moded_write(mode: str, flags: int, write: str) -> str:
    options = f"tt_dump_flags = {flags};"
    if mode != PYDANTIC:
        options += f" tt_json_python_floats = true; tt_json_in_model = {int(mode == FIELDED)};"
    return f"{options} {write}{' tt_json_unfit(&out, line);' if mode in (JSONABLE, FIELDED) else ''}"


def answer_mode(spec: RouteSpec) -> str:
    return JSONABLE if spec.python else FIELDED if spec.explicit else PYDANTIC


def written_value(answer: Answer, spec: RouteSpec, specs: list[DumpSpec]) -> str:
    fields = spec.flags.fields
    picked = "" if fields is None else f"tt_dump_select({specs.index(fields) + 1}); "
    write = styled(spec.style, f"{picked}{writer(answer.shown)}(&out, {answer.held});")
    return answer.written(moded_write(answer_mode(spec), spec.flags.bits, write))


def styled(style: int, write: str) -> str:
    if not style:
        return write
    return f"tt_json_style = {style & RUNTIME}; {write} tt_json_restyle(&out, line);"


def dump_function(answer: Answer, mode: str, flags: int = 0, left: str = "") -> str:
    write = moded_write(mode, flags, f"{writer(answer.shown)}(&out, {answer.held});")
    made = answer.written(write)
    head = f"static tt_str tt_web_{answer.name}({passed(answer.type, 'v')[0]}, int line)"
    spaces = (
        "tt_str j = tt_text_take(&out); tt_str s = tt_web_dumps(&j, -1, true, false, line); tt_drop_str(&j); return s;"
    )
    done = f"if (tt_unwinding) return tt_jv_made(&out); {spaces if mode == LINE else 'return tt_text_take(&out);'}"
    return f"{head} {{ (void)line; {left}tt_text out = {{0}}; {made} {done} }}"


def field_types(prog: Program, name: str) -> list[Type]:
    if name in crossing(prog).models:
        model = crossing(prog).models[name]
        return [*(f.type for f in model.fields), *(c.type for c in model.computed)]
    found = prog.classes.get(name)
    return [] if found is None else list(found.fields.values())


def parts(prog: Program, t: Type, seen: set[str]) -> Iterator[Type]:
    yield t
    for part in components(t):
        yield from parts(prog, part, seen)
    if isinstance(t, ClassT) and t.name not in seen:
        seen.add(t.name)
        for part in field_types(prog, t.name):
            yield from parts(prog, part, seen)


MODEL_OF_FIELDS = "write a model with the fields to send, and name it in `response_model`"
LISTED = (", from which FastAPI takes nothing out", ", for which FastAPI sends `[]`")


def picks_from(prog: Program, fields: DumpSpec, t: Type) -> bool:
    if isinstance(t, OptT | UnionT):
        return any(picks_from(prog, fields, m) for m in members_of(present(t) or t))
    if isinstance(t, ListT | TupleT):
        entries = [entry for node in (fields.include, fields.exclude) if node is not None for entry in node.entries]
        return any(isinstance(entry.name, int) or entry.name == ALL for entry in entries)
    return isinstance(t, DictT) or t == JSONV or (isinstance(t, ClassT) and t.name in crossing(prog).models)


def refused_fields(prog: Program, fields: DumpSpec | None, t: Type) -> tuple[str, str] | None:
    if fields is None or picks_from(prog, fields, t):
        return None
    listed = isinstance(t, ListT)
    sent = LISTED[fields.include is not None] if listed else ""
    return (
        f"`response_model_include` and `response_model_exclude` pick fields of a model, and this answer is "
        f"{show(t)}{sent}",
        'write `{"__all__": {"name"}}` for the fields of each item' if listed else MODEL_OF_FIELDS,
    )


def refused_style(prog: Program, style: int, t: Type) -> tuple[str, str] | None:
    found = list(parts(prog, t, set())) if style else []
    if style & UJSON and any(p in (FLOAT, JSONV) for p in found):
        return (
            "`UJSONResponse` writes a float with the rules of the `ujson` package, which typethon does not repeat, "
            "so an answer that holds a float or `Any` is refused",
            "use `JSONResponse`",
        )
    if style & ORJSON and not style & NON_STR and any(isinstance(p, DictT) and p.key != STR for p in found):
        return (
            "`orjson.dumps` raises for a dict key that is not a `str` unless `option` has `orjson.OPT_NON_STR_KEYS`",
            "make the keys `str`, or add `orjson.OPT_NON_STR_KEYS`",
        )
    return None


def check_answers(prog: Program, server: WebServer, errors: Diagnostics) -> None:
    for e, callee in [*prog.calls.items()]:
        if isinstance(callee, DerivedFn) and callee.name == "web_respond":
            with errors.within():
                check_answer(prog, server.specs[callee.given[0]], e.args[1], callee.types)


def check_answer(prog: Program, spec: RouteSpec, value: ast.expr, model: tuple[Type, ...]) -> None:
    t = prog.types[value]
    if t in (RESPONSE, NONE):
        return
    refused = refused_style(prog, spec.style, t) or refused_fields(prog, spec.flags.fields, model[0] if model else t)
    if refused is not None:
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, refused[0], help_only(refused[1]))


def reshaping(call: DerivedCall, t: Type) -> Type | None:
    [model] = call.named or (None,)
    return None if t == RESPONSE or model in (None, t, NONE) else model


def crossed(answer: Answer) -> JsonUse:
    if answer.type in (NONE, RESPONSE):
        return JsonUse()
    if answer.model is None or answer.trees is None:
        return JsonUse(written=(answer.type,))
    model, written, lent = (answer.model,), tuple(answer.trees.written), tuple(answer.trees.lent)
    return JsonUse(written=(*written, *model), read=model, lent=lent)


def answered(answer: Answer, call: DerivedCall, text: str) -> CText:
    made = () if answer.trees is None else answer.trees.texts
    return written_as(answer.name, call, text, crossed(answer), made)


def answer_of(name: str, call: DerivedCall, t: Type, model: Type | None) -> Answer:
    return Answer(name, t, model, None if model is None else AttributeTrees(call.prog, model))


def value_type(call: DerivedCall) -> Type:
    return call.types[1] if len(call.types) > 1 else NONE


def respond(call: DerivedCall) -> CText:
    spec, t = server_of(call.prog).specs[call.given[0]], value_type(call)
    model = reshaping(call, t)
    name = named("respond", call, t, model)
    if t == RESPONSE:
        return written_as(name, call, sent_response(name, SENT))
    if t == NONE:
        return empty(call)
    answer = answer_of(name, call, t, model)
    return answered(answer, call, answer_function(answer, spec, crossing(call.prog).specs))


def text(call: DerivedCall) -> CText:
    name, spec = named("text", call), server_of(call.prog).specs[call.given[0]]
    return written_as(name, call, text_answer(name, spec, JSON_TYPE))


def empty(call: DerivedCall) -> CText:
    name, spec = named("empty", call), server_of(call.prog).specs[call.given[0]]
    media = TEXT_CLASSES.get(spec.response_class, JSON_TYPE)
    body = f"(void)out; tt_web_empty(request, {spec.route.status_code}, {quoted(media)});"
    return written_as(name, call, put(name, "", body))


def send(call: DerivedCall) -> CText:
    return written_as("send", call, sent_response("send", SENT))


def lead(call: DerivedCall) -> CText:
    settled = f"if ({STATUS}.has) c->response->status = (int){STATUS}.val;"
    return written_as("lead", call, sent_response("lead", settled))


def merge(call: DerivedCall) -> CText:
    name, spec = named("merge", call), server_of(call.prog).specs[call.given[0]]
    json = str(spec.response_class == "JSONResponse").lower()
    settled = f"if ({STATUS}.has) tt_web_settle(c, (int){STATUS}.val, {json});"
    return written_as(name, call, sent_response(name, settled, "if (c->direct) return; "))


def dumped(kind: str, mode: str, call: DerivedCall) -> CText:
    [t] = call.types or [NONE]
    model = reshaping(call, t)
    name, flags = named(kind, call, t, model), call.given[0] if call.given else 0
    answer = answer_of(name, call, t, model)
    return answered(answer, call, dump_function(answer, mode, flags))


def line(call: DerivedCall) -> CText:
    [t] = call.types or [NONE]
    name = named("line", call, t)
    answer = Answer(name, t)
    held = members_of(present(t) or t)
    model = call.given == (1,) and all(isinstance(m, ClassT) and m.name in crossing(call.prog).models for m in held)
    absent = none_test(t, f"(*{passed(t, 'v')[1]})") if call.given == (1,) else None
    left = "" if absent is None else f"if ({absent}) return tt_no_str(); "
    text = dump_function(answer, PYDANTIC, NAMES, left) if model else dump_function(answer, LINE, 0, left)
    return answered(answer, call, text)


def encoded(call: DerivedCall) -> CText:
    [t] = call.types
    name = named("encoded", call, t)
    head = f"static tt_bytes tt_web_{name}({ctype(t)} *v, int line)"
    return written_as(name, call, f"{head} {{ (void)line; return tt_bytes_new(v->ptr, v->len); }}")


def unset(call: DerivedCall) -> CText:
    t = call.result
    name = named("unset", call, t)
    return written_as(name, call, f"static {ctype(t)} tt_web_{name}(int line) {{ (void)line; return {zero(t)}; }}")


def parsed(kind: str, write: Callable[[str, Type], str], call: DerivedCall) -> CText:
    name = named(kind, call, call.result)
    return written_as(name, call, write(name, call.result), JsonUse(read=(call.result,)))


def is_grouped(found: Read) -> bool:
    return found.param.kind is not ParamKind.BODY and not found.param.embed


def given(call: DerivedCall) -> CText:
    found, name = server_of(call.prog).reads[call.given[0]], named("given", call)
    group = group_of(call.prog, found.param.info.type) if is_grouped(found) else None
    return written_as(name, call, value_given(name, found) if group is None else model_given(name, found, group))


def read(call: DerivedCall) -> CText:
    prog, t = call.prog, call.result
    found = server_of(prog).reads[call.given[0]]
    name = named("read", call, t)
    if holds_files(found):
        return written_as(name, call, file_reader(name, found, t))
    group = group_of(call.prog, t) if is_grouped(found) else None
    made = value_reader(name, found, t) if group is None else model_reader(name, found, t, group)
    return written_as(name, call, made, JsonUse(read=(t,), constrained=((t, found.param.info.constraints),)))


def serve(call: DerivedCall) -> CText:
    return written_as("serve", call, f"{STARTED};")


EMITTERS: dict[str, Callable[[DerivedCall], CText]] = {
    "given": given,
    "read": read,
    "unset": unset,
    "respond": respond,
    "text": text,
    "empty": empty,
    "send": send,
    "lead": lead,
    "serve": serve,
    "merge": merge,
    "json": partial(dumped, "json", JSONABLE),
    "key": partial(dumped, "key", JSONABLE),
    "dump_key": partial(dumped, "dump_key", PYDANTIC),
    "fielded_key": partial(dumped, "fielded_key", FIELDED),
    "dump": partial(dumped, "dump", PYDANTIC),
    "fielded": partial(dumped, "fielded", FIELDED),
    "line_typed": partial(dumped, "line_typed", PYDANTIC),
    "line": line,
    "request_json": partial(parsed, "request", request_reader),
    "encoded": encoded,
    "ws_json": partial(parsed, "ws_json", message_reader),
}
