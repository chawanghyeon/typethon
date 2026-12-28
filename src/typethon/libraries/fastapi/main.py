from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import drop
from typethon.libraries.fastapi.answers import HTML, JSON_TYPE, STARTED, server_of
from typethon.libraries.fastapi.openapi.document import ROOT_RAW, docs_page, openapi_bytes, redoc_page
from typethon.libraries.fastapi.openapi.pages import oauth2_redirect_page
from typethon.libraries.fastapi.readers import quoted
from typethon.libraries.fastapi.web_model import Mount, RouteSpec, WebApp, WebServer
from typethon.libraries.pydantic.json_schema import definitions_of
from typethon.middle.function_names import INIT
from typethon.middle.program import DerivedFn, Func, Program
from typethon.middle.types import ClassT

ANSWERS = ("web_respond", "web_text", "web_empty")
NO_ROW = "{NULL, NULL, NULL, NULL, 0, 0, NULL, false, 0, -1, false}"
LIFESPAN = "$lifespan"
INNER = "$inner"
ENTRY = "$web_entry"
REQUEST = "$make_request"
MOUNT_REST = "/{path:path}"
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
SERVE = """STARTED {
    static tt_web_table table = TABLE;
    (void)line;
    if (!tt_loop_claim()) return 0;
    tt_str host = tt_copy_str(given);
    tt_web_end_text(&host);
    table.host = host.ptr;
    table.port = (int)port;
    table.info = info;
    table.access = access;
    BEFORE
    int status = tt_web_run(&table, tt_web_app);
    AFTER
    tt_drop_str(&host);
    return tt_web_stopped(status);
}"""


@dataclass(frozen=True)
class Page:
    path: str
    media: str
    body: str


def described(prog: Program, server: WebServer) -> None:
    named = definitions_of(prog)
    for app in server.apps:
        app.named = named
    for call, target in prog.calls.items():
        if not isinstance(target, DerivedFn):
            continue
        if target.name == "web_read":
            server.reads[target.given[0]].param.info.type = prog.types[call]
        elif target.name in ANSWERS and target.types:
            server.specs[target.given[0]].route.returns = target.types[0]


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
    func = prog.funcs.get(LIFESPAN)
    return [] if func is None else background_job(func, "life", "")


def inner_job(prog: Program) -> list[str]:
    func = prog.funcs.get(INNER)
    if func is None:
        return ["static tt_task *tt_web_inner_new(void *request) { (void)request; return NULL; }"]
    return background_job(func, "inner", "request")


def text_function(app: int, key: str) -> str:
    return f"$text_{app}_{key}"


def late_function(key: str) -> str:
    return f"$late_{key}"


def entries(server: WebServer) -> set[str]:
    texts = {text_function(app.index, key) for app in server.apps for key in app.slots}
    return {LIFESPAN, INNER, ENTRY, REQUEST, *texts, *map(late_function, server.late)}


def runtime_texts(server: WebServer) -> tuple[list[str], str, str]:
    slots = [(app.index, key, slot) for app in server.apps for key, slot in app.slots.items()]
    if not slots:
        return [], "", ""
    lines = [f"static tt_str tt_web_info_store[{len(slots)}];"]
    before, after = " tt_web_info = tt_web_info_store;", ""
    for index, key, slot in slots:
        before += f" tt_web_info[{slot}] = {c_function(text_function(index, key))}(); if (tt_unwinding) tt_report();"
        before += f" tt_web_end_text(&tt_web_info[{slot}]);"
        after += f" tt_drop_str(&tt_web_info[{slot}]);"
    return lines, before, after


def late_options(server: WebServer) -> tuple[list[str], str, str]:
    before = ""
    for key in server.late:
        given = f"{c_function(late_function(key))}(); if (tt_unwinding) tt_report();"
        if key == "port":
            before += f" if (table.port < 0) {{ table.port = (int){given} }}"
        else:
            before += f" if (!table.host) {{ tt_web_host_text = {given} tt_web_end_text(&tt_web_host_text);"
            before += " table.host = tt_web_host_text.ptr; }"
    if "host" not in server.late:
        return [], before, ""
    return ["static tt_str tt_web_host_text;"], before, " if (tt_web_host_text.ptr) tt_drop_str(&tt_web_host_text);"


def web_main(prog: Program) -> list[str]:
    server = server_of(prog)
    entry = prog.funcs[ENTRY].ret
    m, frame = mangle(entry), ctype(entry)
    lines, given = table(prog, server)
    before, after = "tt_http_sockets = &tt_ws_upgrades; tt_http_class_name = tt_exception_class_name;", ""
    if INIT in prog.funcs and not server.commanded:
        before += f" {c_function(INIT)}(); if (tt_unwinding) tt_report();"
        after = "tt_drop_values();"
    texts, filled, freed = runtime_texts(server)
    kept, chosen, released = late_options(server)
    lines, before, after = [*texts, *kept, *lines], before + filled + chosen, after + freed + released
    life = [*lifespan_job(prog), *inner_job(prog)]
    before += "" if server.raw_bodies else " tt_http_body_cap = tt_web_body_cap;"
    before += " tt_http_lifespan = tt_web_life_new;" if LIFESPAN in prog.funcs else ""
    made = f"job->request = {c_function(REQUEST)}((int64_t)(intptr_t)&job->ctx); "
    plain = "job->request.f_$handle = (int64_t)(intptr_t)&job->ctx; "
    kept = server.request_state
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
        f"job->frame = {c_function(ENTRY)}(&job->request); "
        "job->task.poll = tt_web_poll; job->task.drop = tt_web_done; job->task.frame = job; return &job->task; }",
        (SERVE if server.commanded else MAIN)
        .replace("STARTED", STARTED)
        .replace("TABLE", given)
        .replace("BEFORE", before)
        .replace("AFTER", after),
    ]
