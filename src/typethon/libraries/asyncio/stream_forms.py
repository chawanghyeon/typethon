import ast

from typethon.diagnostics.errors import help_only
from typethon.libraries.asyncio.loop_forms import LIMIT, MODULE, LoopForms
from typethon.libraries.asyncio.stream_prelude import READER, SERVER, WRITER
from typethon.middle.natives import built
from typethon.syntax.astutil import (
    assigning,
    called,
    called_name,
    loaded,
    named,
    part_of,
    placed,
    source_text,
    string_literal,
    visited,
)
from typethon.syntax.import_forms import reads_member

STREAM_CALLS = ("open_connection", "start_server")
OPENED = {"host": None, "port": None, "limit": LIMIT}
LISTENED = {**OPENED, "backlog": 100, "reuse_address": True, "reuse_port": False}
HANDLER, LABEL = "client_connected_cb", "asyncio.start_server"
EXTRA = ("peername", "sockname")
HANDLED = "`asyncio.start_server` runs its handler as a task for each connection, which cannot borrow what `{}` reads"
HANDLED_FIX = help_only(
    "pass an `async def` function, a lambda that calls one, or a method of an object that a variable holds"
)
BUILT = "`{}` is not supported: a stream here belongs to a socket or a child process, and nothing else feeds one"
BUILT_FIX = help_only(
    "get a reader from `asyncio.open_connection`, `asyncio.start_server` or a child's `stdout`; for standard input, "
    "call `sys.stdin.readline()` in the coroutine, where the other tasks wait until a line comes"
)
EXTRA_FIX = help_only('write `writer.get_extra_info("peername")` or `writer.get_extra_info("sockname")`')


def awaited_server(item: ast.withitem) -> ast.expr | None:
    made = item.context_expr
    call = made.value if isinstance(made, ast.Await) else None
    if isinstance(call, ast.Call) and reads_member(call.func, MODULE, "start_server"):
        return made
    return None


class StreamForms(LoopForms):
    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.stmt:
        first = node.items[0]
        made = awaited_server(first)
        self.generic_visit(node)
        if made is not None:
            target = first.optional_vars
            name = target.id if isinstance(target, ast.Name) else self.fresh("entered", LABEL)
            self.added.append(assigning(name, made, made))
            first.context_expr, first.optional_vars = loaded(name, made), None
        return node

    def asyncio_open_connection(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(READER)
        given = self.given(node, OPENED, f"asyncio.{f.attr}", ("host", "port"))
        return node if given is None else called("$asyncio_open", [given[name] for name in OPENED], node)

    def built_by_hand(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        if named(f.value, (MODULE,)) or self.is_loop(f.value):
            self.used.add(READER)
            self.refuse(node, BUILT.format(source_text(f)), BUILT_FIX)
        return node

    asyncio_StreamReader = asyncio_StreamWriter = asyncio_StreamReaderProtocol = built_by_hand
    method_connect_read_pipe = method_connect_write_pipe = built_by_hand

    def asyncio_start_server(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        self.used.add(SERVER)
        given = self.given(node, {HANDLER: None, **LISTENED}, LABEL, (HANDLER, "port"))
        handler = None if given is None else self.handler(given[HANDLER])
        if given is None or handler is None:
            return node
        accept, start = self.fresh("accept", LABEL), self.fresh("start", LABEL)
        params = "host: str | None, port: int, limit: int, backlog: int, reuse_address: bool, reuse_port: bool"
        source = f"""
async def {accept}(server: {SERVER}) -> None:
    while True:
        wire = await server.accept()
        if wire is None:
            return
        asyncio.create_task({handler}({READER}(wire), {WRITER}(wire)))


async def {start}({params}) -> {SERVER}:
    server = await ttw__asyncio_listen({", ".join(LISTENED)})
    asyncio.create_task({accept}(server))
    return server
"""
        self.added += built(source, node)
        return called(start, [given[name] for name in LISTENED], node)

    def handler(self, given: ast.expr) -> str | None:
        if isinstance(given, ast.Name):
            return given.id
        if isinstance(given, ast.Lambda) and len(given.args.args) == 2 and isinstance(given.body, ast.Call):
            first, second = given.args.args
            return self.wrapped(first.arg, second.arg, given.body)
        if isinstance(given, ast.Attribute) and (isinstance(given.value, ast.Name) or called_name(given.value)):
            given.value = self.kept(given.value, LABEL)
            reader, writer = self.fresh("reader", LABEL), self.fresh("writer", LABEL)
            call = ast.Call(given, [loaded(reader, given), loaded(writer, given)], [])
            return self.wrapped(reader, writer, placed(call, given))
        self.refuse(given, HANDLED.format(source_text(given)), HANDLED_FIX)
        return None

    def wrapped(self, reader: str, writer: str, body: ast.Call) -> str:
        name = self.fresh("handle", LABEL)
        [made] = built(f"async def {name}({reader}: {READER}, {writer}: {WRITER}) -> None:\n    pass\n", body)
        assert isinstance(made, ast.AsyncFunctionDef)
        made.body = [placed(ast.Expr(placed(ast.Await(body), body)), body)]
        self.added.append(made)
        return name

    def method_get_extra_info(self, node: ast.Call, f: ast.Attribute) -> ast.expr:
        text = string_literal(node.args[0]) if len(node.args) == 1 and not node.keywords else None
        if text is None or text not in EXTRA:
            self.refuse(node, "`get_extra_info` gives the `peername` or the `sockname` of a connection here", EXTRA_FIX)
            return node
        return placed(ast.Call(part_of(visited(self, f.value), text, f), [], []), node)
