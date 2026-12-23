from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from typethon.codegen.c_types import c_function, ctype, drop, duplicate, mangle, variants, zero
from typethon.codegen.intrinsics import c_string
from typethon.codegen.json import dropped, read_into
from typethon.codegen.json_names import writer
from typethon.codegen.web_readers import (
    file_reader,
    holds_files,
    message_reader,
    model_given,
    model_names,
    model_reader,
    quoted,
    read_function,
    request_reader,
)
from typethon.diagnostics.errors import UsageError
from typethon.middle.program import INIT, Func, Program, WebSite
from typethon.middle.types import (
    BOOL,
    CHANGED_KIND,
    FLOAT,
    INT,
    JSONV,
    NONE,
    NUMBER,
    STR,
    WIDENED,
    ClassT,
    DictT,
    Type,
    UnionT,
    components,
    is_copy,
    present,
    show,
)
from typethon.middle.web_model import (
    NON_STR,
    ORJSON,
    RUNTIME,
    UJSON,
    Constraints,
    ModelFlags,
    Mount,
    ParamKind,
    Read,
    RouteSpec,
    WebApp,
    WebServer,
)
from typethon.openapi.document import ROOT_RAW, docs_page, openapi_bytes, redoc_page
from typethon.openapi.pages import oauth2_redirect_page
from typethon.openapi.schema import definitions_of

RESPONSE = ClassT("WebResponse")
HTML = "text/html; charset=utf-8"
PYDANTIC, JSONABLE, FIELDED, LINE = "pydantic", "jsonable", "fielded", "line"
MODES = {"json": JSONABLE, "fielded": FIELDED}
JSON_TYPE = "application/json"
NO_ROW = "{NULL, NULL, NULL, NULL, 0, 0, NULL, false, 0, -1, false}"
MOUNT_REST = "/{path:path}"
TEXT_CLASSES = {"HTMLResponse": HTML, "PlainTextResponse": "text/plain; charset=utf-8", "Response": None}
MAIN = """int main(int argc, char **argv) {
    char top;
    tt_runtime_init(&top);
    static tt_web_table table = TABLE;
    int status = tt_web_options(argc, argv, &table);
    if (status >= 0) return status;
    BEFORE
    status = tt_web_run(&table, tt_web_app);
    AFTER
    tt_handles_free_all();
    tt_out_flush();
    tt_forget_raised();
    tt_check_allocs();
    if (tt_unwinding) tt_report();
    return status;
}"""


@dataclass
class Crossing:
    written: list[Type] = field(default_factory=list)
    read: list[Type] = field(default_factory=list)
    loaded: list[Type] = field(default_factory=list)
    constrained: list[tuple[Type, Constraints]] = field(default_factory=list)
    subsets: list[tuple[str, ClassT, frozenset[str]]] = field(default_factory=list)
    glue: list[str] = field(default_factory=list)


def replied(status: int, media: str | None) -> str:
    return f"tt_web_reply(tt_web_of(request), {status}, {quoted(media)}, &out);"


def passed(t: Type) -> tuple[str, str]:
    return (f"{ctype(t)} v", "&v") if is_copy(t) else (f"{ctype(t)} *v", "v")


def put(name: str, params: str, body: str) -> str:
    return f"static void tt_web_{name}(void *request, {params}int line) {{ (void)line; tt_text out = {{0}}; {body} }}"


def text_answer(name: str, spec: RouteSpec, media: str | None) -> str:
    reply = replied(spec.route.status_code, media)
    return put(name, "tt_str *v, ", f"tt_text_put(&out, v->ptr, (size_t)v->len); {reply}")


def sent_response(name: str, merged: RouteSpec | None) -> str:
    header = "tt_web_header_text(c, &v->f_headers.f_names.data[i], &v->f_headers.f_values.data[i]);"
    params, status = f"void *request, {ctype(RESPONSE)} *v, int line", "v->f_given_status"
    json = merged is not None and merged.response_class == "JSONResponse"
    settled = (
        f"if ({status}.has) tt_web_settle(c, (int){status}.val, {str(json).lower()});"
        if merged is not None
        else "if (c->answered) tt_web_reset(c); "
        f"c->response->status = {status}.has ? (int){status}.val : 200; c->direct = c->answered = true; "
        "c->live = v->f_live && v->f_body.len == 0; "
        "tt_drop_str(&c->response->body); c->response->body = tt_str_new(v->f_body.ptr, v->f_body.len);"
    )
    skipped = "if (c->direct) return; " if merged is not None else ""
    return (
        f"static void tt_web_{name}({params}) {{ (void)line; tt_web_ctx *c = tt_web_of(request); {skipped}{settled} "
        f"for (int64_t i = 0; i < v->f_headers.f_names.len; i++) {header} }}"
    )


def fields_of(flags: ModelFlags) -> ModelFlags | None:
    return flags if flags.include is not None or flags.exclude else None


def subset_name(name: str) -> str:
    return f"tt_web_subset_{name}"


def subset(prog: Program, name: str, flags: ModelFlags, t: Type) -> tuple[str, ClassT, frozenset[str]]:
    if not isinstance(t, ClassT) or t.name not in prog.models:
        raise UsageError(f"`response_model_include` and `response_model_exclude` pick fields of a model, not {show(t)}")
    model = prog.models[t.name]
    names = {*(f.name for f in model.fields), *(c.name for c in model.computed)}
    kept = names if flags.include is None else names & set(flags.include)
    return subset_name(name), t, frozenset(kept - set(flags.exclude))


def reshaped(t: Type, model: Type, value: str, final: str) -> str:
    fail = "tt_raise_str(TT_VALUE_ERROR, tt_str_view(e.data.ptr, (int64_t)e.data.len), line);"
    return (
        f"tt_text raw = {{0}}; tt_json_keep = true; {writer(t)}(&raw, {value}); tt_json_keep = false; "
        "tt_str text = tt_jv_made(&raw); tt_json_doc doc = {0}; "
        f'tt_errors e = {{0}}; tt_loc at = {{NULL, "response", 0}}; {ctype(model)} r = {zero(model)}; '
        "tt_writing answer = tt_writing_begin(); tt_json *node = tt_jv(&text, &doc, line); "
        f"if (!tt_unwinding) {{ {read_into(model, None, 'node, &r, &e, &at')} if (!ok && !tt_unwinding) {fail} }} "
        f"tt_writing_set(&answer); if (!tt_unwinding) {{ {final} }} {dropped(model, '&r')} "
        "tt_errors_drop(&e); tt_json_free(&doc); tt_drop_str(&text);"
    )


def modeled(site: WebSite) -> Type | None:
    reshapes = site.kind in ("respond", "dump", "fielded") and site.type != RESPONSE
    return None if not reshapes or site.model in (None, site.type, NONE) else site.model


def text_type(spec: RouteSpec, site: WebSite) -> str | None:
    if site.kind == "text":
        return JSON_TYPE
    kind = spec.response_class
    return TEXT_CLASSES[kind] if kind in TEXT_CLASSES and site.type == STR else None


def answer_function(name: str, spec: RouteSpec, site: WebSite) -> str:
    status, kind, t = spec.route.status_code, spec.response_class, site.type
    if t == RESPONSE:
        return sent_response(name, None)
    if t == NONE:
        media = TEXT_CLASSES.get(kind, JSON_TYPE)
        return put(name, "", f"(void)out; tt_web_empty(request, {status}, {quoted(media)});")
    if kind == "RedirectResponse" and t == STR:
        call = f"tt_web_moved(tt_web_of(request), {status}, v);"
        return put(name, "tt_str *v, ", f"(void)out; {call}")
    if site.kind == "text" or (kind in TEXT_CLASSES and t == STR):
        return text_answer(name, spec, text_type(spec, site))
    made = f"{written_value(name, spec, site)} if (tt_unwinding) {{ tt_free(out.ptr); return; }}"
    return put(name, f"{passed(t)[0]}, ", f"{made} {replied(status, JSON_TYPE)}")


def moded_write(mode: str, flags: int, write: str) -> str:
    options = f"tt_dump_flags = {flags};"
    if mode != PYDANTIC:
        options += f" tt_json_python_floats = true; tt_json_in_model = {int(mode == FIELDED)};"
    return f"{options} {write}{' tt_json_unfit(&out, line);' if mode in (JSONABLE, FIELDED) else ''}"


def answer_mode(spec: RouteSpec) -> str:
    return JSONABLE if spec.python else FIELDED if spec.explicit else PYDANTIC


def written_value(name: str, spec: RouteSpec, site: WebSite) -> str:
    model, mode = modeled(site), answer_mode(spec)
    t, value = site.type, passed(site.type)[1]
    final = writer(model or t) if fields_of(spec.flags) is None else subset_name(name)
    write = styled(spec.style, f"{final}(&out, {value if model is None else '&r'});")
    write = moded_write(mode, spec.flags.bits, write)
    return writing(write if model is None else reshaped(t, model, value, write))


def styled(style: int, write: str) -> str:
    if not style:
        return write
    return f"tt_json_style = {style & RUNTIME}; {write} tt_json_restyle(&out, line);"


def writing(body: str) -> str:
    return f"tt_writing was = tt_writing_begin(); {body} tt_writing_set(&was);"


def written(site: WebSite, mode: str, flags: int = 0) -> tuple[str, str]:
    t, model = site.type, modeled(site)
    param, value = passed(t)
    write = moded_write(mode, flags, f"{writer(model or t)}(&out, {value if model is None else '&r'});")
    return param, writing(write if model is None else reshaped(t, model, value, write))


def dumped(name: str, site: WebSite, mode: str, flags: int = 0) -> str:
    param, write = written(site, mode, flags)
    head = f"static tt_str tt_web_{name}({param}, int line)"
    spaces = (
        "tt_str j = tt_text_take(&out); tt_str s = tt_web_dumps(&j, -1, true, false, line); tt_drop_str(&j); return s;"
    )
    done = f"if (tt_unwinding) return tt_jv_made(&out); {spaces if mode == LINE else 'return tt_text_take(&out);'}"
    return f"{head} {{ (void)line; tt_text out = {{0}}; {write} {done} }}"


def encoded(name: str, t: Type) -> str:
    return (
        f"static tt_bytes tt_web_{name}({ctype(t)} *v, int line) {{ (void)line; return tt_bytes_new(v->ptr, v->len); }}"
    )


def unset(name: str, t: Type) -> str:
    return f"static {ctype(t)} tt_web_{name}(int line) {{ (void)line; return {zero(t)}; }}"


def to_json(name: str, site: WebSite) -> str:
    t, wrap = site.type, site.model
    kept = "r" if wrap is None else f"tt_some_{mangle(wrap)}(r)"
    made = f"{ctype(JSONV)} r = {{0}}; r.f_text = tt_text_str(&out); r.f_objects = objects; return {kept};"
    param, value = ("", "") if t == NONE else passed(t)
    write = 'tt_json_puts(&out, "null");' if t == NONE else f"{writer(t)}(&out, {value});"
    options = f"tt_json_python_floats = tt_json_keep = true; tt_json_objects = {str(site.k == 1).lower()};"
    body = f"bool objects; {writing(f'{options} {write} objects = tt_json_objects;')}"
    failed = f"if (tt_unwinding) {{ tt_free(out.ptr); return {zero(wrap or JSONV)}; }}"
    head = f"static {ctype(wrap or JSONV)} tt_web_{name}({param + ', ' if param else ''}int line)"
    return f"{head} {{ (void)line; tt_text out = {{0}}; {body} {failed} {made} }}"


def loaded_as(t: Type) -> str:
    return f"tt_model_loads_{mangle(t)}(&v->f_text, true, line)"


def from_json(name: str, t: Type) -> str:
    return f"static {ctype(t)} tt_web_{name}({ctype(JSONV)} *v, int line) {{ return {loaded_as(t)}; }}"


def opened(name: str, t: Type) -> str:
    items, key = ("r.vals", "r.keys.data[i]") if isinstance(t, DictT) else ("r", "")
    loc = f'{key}.len == 3 && memcmp({key}.ptr, "loc", 3) == 0' if key else "false"
    marked = (
        f"for (int64_t i = 0; i < {items}.len; i++) {{ {ctype(JSONV)} *item = &{items}.data[i]; "
        "char first = item->f_text.len ? item->f_text.ptr[0] : 0; "
        "item->f_shared = first == '{' || first == '['; "
        f"item->f_tuples = tt_model_mode((int)v->f_tuples, {loc}); }}"
    )
    head = f"static {ctype(t)} tt_web_{name}({ctype(JSONV)} *v, int line)"
    return f"{head} {{ {ctype(t)} r = {loaded_as(t)}; {marked} return r; }}"


def again(name: str, t: Type) -> str:
    head = f"static {ctype(t)} tt_web_{name}({ctype(t)} *v, int line)"
    return f"{head} {{ (void)line; return tt_copy_{mangle(t)}(v); }}"


TYPED: dict[str, Callable[[str, Type], str]] = {
    "from_json": from_json,
    "opened": opened,
    "again": again,
    "request": request_reader,
    "ws_json": message_reader,
    "unset": unset,
    "encoded": encoded,
}


def raised_change(t: Type) -> str:
    return f'tt_raise(TT_RUNTIME_ERROR, "{CHANGED_KIND}", line); return {zero(t)};'


def number_held(name: str, site: WebSite) -> str:
    assert isinstance(site.model, UnionT)
    param, value = passed(site.model)

    def read(member: Type, field: str) -> str:
        if member not in (INT, FLOAT, BOOL):
            return raised_change(site.type)
        if member == FLOAT and site.type == INT:
            return f"return tt_float_to_int(u->{field}, line);"
        return f"return ({ctype(site.type)})u->{field};"

    head = f"static {ctype(site.type)} tt_web_{name}({param}, int line)"
    return f"{head} {{ (void)line; {ctype(site.model)} *u = {value}; {variants(site.model, read, 'u->tag')} }}"


def widened(name: str, site: WebSite) -> str:
    source, target = site.model, site.type
    held, taken = present(source), present(target)
    assert source is not None and held is not None and isinstance(taken, UnionT)
    param, value = passed(source)

    def kept(member: Type, place: str) -> str:
        if member not in taken.members:
            return raised_change(target)
        i = taken.members.index(member)
        copied = duplicate(member, place)
        made = f"({ctype(taken)}){{{i}, .m{i} = {copied}}}"
        return f"return {made if taken == target else f'tt_some_{mangle(target)}({made})'};"

    absent, inner = "", "p"
    if held != source:
        nothing = f"return {zero(target)};" if taken != target else raised_change(target)
        absent, inner = f"if (!p->has) {{ {nothing} }} ", f"tt_val_{mangle(source)}(p)"
    head = f"static {ctype(target)} tt_web_{name}({param}, int line)"
    start = f"{ctype(source)} *p = {value}; {absent}{ctype(held)} *u = {inner};"
    rest = kept(held, "(*u)")
    if isinstance(held, UnionT):
        rest = variants(held, lambda member, name: kept(member, f"u->{name}"), "u->tag")
    return f"{head} {{ (void)line; {start} {rest} }}"


HELD: dict[str, Callable[[str, WebSite], str]] = {"to_json": to_json, NUMBER: number_held, WIDENED: widened}


def typed_function(name: str, site: WebSite) -> str:
    if site.kind in HELD:
        return HELD[site.kind](name, site)
    if site.kind in TYPED:
        return TYPED[site.kind](name, site.type)
    if site.kind == "send":
        return sent_response(name, None)
    return dumped(name, site, MODES.get(site.kind, PYDANTIC), site.k)


def lined(prog: Program, name: str, site: WebSite) -> str:
    model = site.k == 1 and isinstance(site.type, ClassT) and site.type.name in prog.models
    return dumped(name, site, PYDANTIC if model else LINE)


def site_function(prog: Program, server: WebServer | None, name: str, site: WebSite) -> str:
    if site.kind == "line":
        return lined(prog, name, site)
    found = None if server is None else served_function(prog, server, name, site)
    return typed_function(name, site) if found is None else found


def param_function(prog: Program, read: Read, name: str, site: WebSite) -> str:
    grouped = read.param.kind is ParamKind.FORM and not read.param.embed
    given = model_names(prog, read.param.info.type) if grouped and site.kind == "given" else None
    if given is not None:
        return model_given(name, given)
    fields = model_names(prog, site.type)
    if fields is not None and read.param.kind is not ParamKind.BODY and (grouped or not read.embed):
        return model_reader(name, read, site.type, fields)
    if site.kind == "read" and holds_files(site.type):
        return file_reader(name, read, site.type)
    return read_function(name, read, site)


def served_function(prog: Program, server: WebServer, name: str, site: WebSite) -> str | None:
    if site.kind in ("given", "read"):
        return param_function(prog, server.reads[site.k], name, site)
    if site.kind == "merge":
        return sent_response(name, server.specs[site.k])
    if site.kind in ("respond", "text", "empty"):
        return answer_function(name, server.specs[site.k], site)
    return None


def cross(prog: Program, server: WebServer | None, out: Crossing, name: str, site: WebSite) -> None:
    if site.kind in ("request", "from_json", "opened", "ws_json"):
        out.read.append(site.type)
        out.loaded += [site.type] if site.kind in ("from_json", "opened") else []
    elif site.kind == "read" and not holds_files(site.type):
        assert server is not None
        out.read.append(site.type)
        out.constrained.append((site.type, server.reads[site.k].param.info.constraints))
    elif site.kind in ("respond", "json", "dump", "fielded", "to_json", "line_typed", "line") and site.type not in (
        NONE,
        RESPONSE,
    ):
        out.written.append(site.type)
        model = modeled(site)
        out.read += [model] if model is not None else []
        out.written += [model] if model is not None else []
        if site.kind == "respond":
            assert server is not None
            cross_answer(prog, server.specs[site.k], out, name, site)


def cross_answer(prog: Program, spec: RouteSpec, out: Crossing, name: str, site: WebSite) -> None:
    check_style(prog, spec.style, site.type)
    model = modeled(site)
    if fields_of(spec.flags) is not None:
        out.subsets.append(subset(prog, name, spec.flags, site.type if model is None else model))


def crossing(prog: Program) -> Crossing:
    out = Crossing()
    for n, site in enumerate(prog.web_sites):
        cross(prog, prog.web, out, f"{site.kind}_{n}", site)
        out.glue.append(site_function(prog, prog.web, f"{site.kind}_{n}", site))
    return out


@dataclass(frozen=True)
class Page:
    path: str
    media: str
    body: str


def described(prog: Program, server: WebServer) -> None:
    named = definitions_of(prog)
    for app in server.apps:
        app.named = named
    for site in prog.web_sites:
        if site.kind == "read":
            server.reads[site.k].param.info.type = site.type
        elif site.kind in ("respond", "text", "empty") and site.model is not None:
            server.specs[site.k].route.returns = site.model


def pages(app: WebApp, root: str) -> list[Page]:
    if app.openapi_url is None:
        return []
    shown = app.openapi_url if "openapi_url" in app.runtime else ""
    found = [Page(app.openapi_url, JSON_TYPE, openapi_bytes(app, root).decode())]
    if app.docs_url is not None:
        found.append(Page(shown + app.docs_url, HTML, docs_page(app, root)))
        shown_docs = shown + app.docs_url if "docs_url" in app.runtime else shown
        if app.oauth2_redirect:
            found.append(Page(shown_docs + app.oauth2_redirect, HTML, oauth2_redirect_page()))
    if app.redoc_url is not None:
        found.append(Page(shown + app.redoc_url, HTML, redoc_page(app, root)))
    return found


def methods_array(name: str, methods: tuple[str, ...]) -> str:
    return f"static const char *const {name}[] = {{{', '.join([*map(quoted, methods), 'NULL'])}}};"


def page_row(page: Page) -> str:
    body, n = c_string(page.body)
    return (
        f"{{{quoted(page.path)}, tt_web_page_methods, {quoted(page.media)}, {body}, {n}, 0, NULL, false, 0, -1, false}}"
    )


def route_row(index: int, spec: RouteSpec) -> str:
    socket, reads = str(spec.route.websocket).lower(), str(spec.reads).lower()
    most = -1 if spec.route.max_body is None else spec.route.max_body
    head = f"{{{quoted(spec.route.path)}, tt_web_methods_{index}, NULL, NULL, 0, {index + 1}, NULL"
    return f"{head}, {socket}, {spec.route.low}, {most}, {reads}}}"


def mount_row(mount: Mount, child: str) -> str:
    pattern = mount.path + MOUNT_REST
    return f"{{{quoted(pattern)}, NULL, NULL, NULL, 0, 0, &{child}, false, 0, -1, false}}"


def mounted_root(parent: str, path: str) -> str:
    return ROOT_RAW if parent == ROOT_RAW or "{" in path else parent + path


@dataclass
class Layout:
    server: WebServer
    lines: list[str]
    tables: int = 0

    def routes(self, app: WebApp, start: int, stop: int) -> list[str]:
        return [route_row(app.first + k, self.server.specs[app.first + k]) for k in range(start, stop)]

    def rows(self, app: WebApp, root: str) -> list[str]:
        rows = [page_row(page) for page in pages(app, root)]
        done = 0
        for mount in app.mounts:
            rows += self.routes(app, done, mount.before)
            done = mount.before
            rows.append(mount_row(mount, self.table(mount.app, mounted_root(root, mount.path))))
        return rows + self.routes(app, done, len(app.routes))

    def table(self, app: WebApp, root: str) -> str:
        rows = self.rows(app, root)
        name = f"tt_web_table_{self.tables}"
        self.tables += 1
        self.lines.append(f"static const tt_web_route {name}_rows[] = {{{', '.join(rows or [NO_ROW])}}};")
        head = f"{{{name}_rows, {len(rows)}, NULL, 0, false, false, NULL, {app.index}, NULL}}"
        self.lines.append(f"static tt_web_table {name} = {head};")
        return name


def table(prog: Program, server: WebServer) -> tuple[list[str], str]:
    described(prog, server)
    lines = [methods_array("tt_web_page_methods", ("GET", "HEAD"))]
    lines += [methods_array(f"tt_web_methods_{i}", spec.route.methods) for i, spec in enumerate(server.specs)]
    root = server.app.root_path.rstrip("/")
    rows = Layout(server, lines).rows(server.app, root)
    lines.append(f"static const tt_web_route tt_web_routes[] = {{{', '.join(rows or [NO_ROW])}}};")
    logs = ", ".join(str(on).lower() for on in (server.info, server.access))
    given = (
        f"{{tt_web_routes, {len(rows)}, {quoted(server.host)}, {server.port}, {logs}, {quoted(root or None)}, 0, NULL}}"
    )
    return lines, given


def background_job(func: Func, name: str, given: str) -> list[str]:
    m, kind = mangle(func.ret), f"tt_web_{name}"
    params = f"void *{given}" if given else "void"
    return [
        f"typedef struct {{ tt_task task; {ctype(func.ret)} frame; }} {kind};",
        f"static bool {kind}_poll(void *p, tt_task *t) {{ return tt_poll_{m}(&(({kind} *)p)->frame, t); }}",
        f"static void {kind}_done(void *p) {{ tt_drop_{m}(&(({kind} *)p)->frame); tt_free(p); }}",
        f"static tt_task *{kind}_new({params}) {{ {kind} *s = tt_alloc(sizeof *s); memset(s, 0, sizeof *s); "
        f"s->frame = {c_function(func.name)}({given}); s->task.poll = {kind}_poll; s->task.drop = {kind}_done; "
        "s->task.frame = s; return &s->task; }",
    ]


def lifespan_job(prog: Program) -> list[str]:
    func = prog.funcs.get("$lifespan")
    return [] if func is None else background_job(func, "life", "")


def inner_job(prog: Program) -> list[str]:
    func = prog.funcs.get("$inner")
    if func is None:
        return ["static tt_task *tt_web_inner_new(void *request) { (void)request; return NULL; }"]
    return background_job(func, "inner", "request")


def runtime_texts(server: WebServer) -> tuple[list[str], str, str]:
    slots = [(app.index, key, slot) for app in server.apps for key, slot in app.slots.items()]
    if not slots:
        return [], "", ""
    lines = [f"static tt_str tt_web_info_store[{len(slots)}];"]
    before, after = " tt_web_info = tt_web_info_store;", ""
    for index, key, slot in slots:
        before += f" tt_web_info[{slot}] = {c_function(f'$text_{index}_{key}')}(); if (tt_unwinding) tt_report();"
        before += f" tt_web_end_text(&tt_web_info[{slot}]);"
        after += f" tt_drop_str(&tt_web_info[{slot}]);"
    return lines, before, after


def web_main(prog: Program) -> list[str]:
    assert prog.web is not None
    entry = prog.funcs["$web_entry"].ret
    m, frame = mangle(entry), ctype(entry)
    lines, given = table(prog, prog.web)
    before, after = "tt_http_sockets = &tt_ws_upgrades; tt_http_class_name = tt_exception_class_name;", ""
    if INIT in prog.funcs:
        before += f" {c_function(INIT)}(); if (tt_unwinding) tt_report();"
        after = "tt_drop_values();"
    texts, filled, freed = runtime_texts(prog.web)
    lines, before, after = [*texts, *lines], before + filled, after + freed
    life = [*lifespan_job(prog), *inner_job(prog)]
    before += "" if prog.web.raw_bodies else " tt_http_body_cap = tt_web_body_cap;"
    before += " tt_http_lifespan = tt_web_life_new;" if "$lifespan" in prog.funcs else ""
    made = f"job->request = {c_function('$make_request')}((int64_t)(intptr_t)&job->ctx); "
    plain = "job->request.f_handle = (int64_t)(intptr_t)&job->ctx; "
    kept = prog.web.request_state
    return [
        *lines,
        *life,
        f"typedef struct {{ tt_task task; tt_web_ctx ctx; {ctype(ClassT('WebRequest'))} request; "
        f"{frame} frame; }} tt_web_job;",
        "static bool tt_web_poll(void *p, tt_task *task) { tt_web_job *job = p; if (!job->ctx.followed) { "
        f"if (!tt_poll_{m}(&job->frame, task)) return false; job->ctx.followed = true; }} "
        "return tt_web_follow(&job->ctx, task); }",
        "static void tt_web_done(void *p) { tt_web_job *job = p; tt_web_inner_drop(&job->ctx); "
        f"tt_drop_{m}(&job->frame); {drop(ClassT('WebRequest'), '&job->request') if kept else ''} "
        "tt_web_ctx_drop(&job->ctx); tt_free(job); }",
        "static tt_task *tt_web_app(tt_request *request, tt_response *response) { "
        "tt_web_job *job = tt_alloc(sizeof *job); memset(job, 0, sizeof *job); "
        "job->ctx.request = request; job->ctx.response = response; "
        f"{made if kept else plain}"
        f"job->frame = {c_function('$web_entry')}(&job->request); "
        "job->task.poll = tt_web_poll; job->task.drop = tt_web_done; job->task.frame = job; return &job->task; }",
        MAIN.replace("TABLE", given).replace("BEFORE", before).replace("AFTER", after),
    ]


def field_types(prog: Program, name: str) -> list[Type]:
    if name in prog.models:
        model = prog.models[name]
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


def check_style(prog: Program, style: int, t: Type) -> None:
    if not style:
        return
    found = list(parts(prog, t, set()))
    if style & UJSON and any(p in (FLOAT, JSONV) for p in found):
        raise UsageError(
            "`UJSONResponse` writes a float with the rules of the `ujson` package, which typethon does not repeat, "
            "so an answer that holds a float or `Any` is refused: use `JSONResponse`"
        )
    if style & ORJSON and not style & NON_STR and any(isinstance(p, DictT) and p.key != STR for p in found):
        raise UsageError(
            "`orjson.dumps` raises for a dict key that is not a `str` unless `option` has `orjson.OPT_NON_STR_KEYS`"
        )
