import ast
import copy

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.names import intrinsic_call, made
from typethon.libraries.fastapi.params import Function, Unit, leaf
from typethon.libraries.fastapi.stream import collected
from typethon.libraries.fastapi.web_model import RouteSpec, Streaming
from typethon.syntax.annotation_parts import subscripts, unquoted
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import parsed_at, placed, tree_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.syntax.flow import has_yield
from typethon.syntax.new_nodes import called, loaded, store_name
from typethon.syntax.statements import is_docstring, replaced_in
from typethon.syntax.walk import Transformer, copied, own_nodes

ITERABLES = ("Iterable", "Iterator", "Generator", "AsyncIterable", "AsyncIterator", "AsyncGenerator")
JSONL = "application/jsonl"
SSE = "text/event-stream"
EVENT_CLASS = "ServerSentEvent"
EVENT = "$sse_event"
GEN = "$gen"
PART = "$part"
LEAD = "$lead"
SENDS = (made("send"), made("respond"))
ENDING = "a route that yields takes `response_class` `StreamingResponse`, a subclass of it or `EventSourceResponse`"


def generator_route(node: Function) -> bool:
    return has_yield(own_nodes(node))


def assigned_media(item: ast.stmt) -> str | None:
    if isinstance(item, ast.Assign) and len(item.targets) == 1 and named(item.targets[0], ("media_type",)):
        return string_literal(item.value)
    return None


def media_of(cls: ast.ClassDef) -> str | None:
    found: str | None = None
    for item in cls.body:
        media = assigned_media(item)
        if media is not None:
            found = media
        elif not (isinstance(item, ast.Pass) or is_docstring(item)):
            raise error_at(item, Code.UNSUPPORTED_SYNTAX, "a subclass of `StreamingResponse` sets only `media_type`")
    return found


def stream_class(e: ast.expr | None, unit: Unit) -> tuple[str, str | None]:
    if e is None:
        return "jsonl", JSONL
    name = unit.imports.web_name(e)
    if name == "EventSourceResponse":
        return "sse", SSE
    if name == "StreamingResponse":
        return "raw", None
    found = unit.defined(e)
    if isinstance(found, ast.ClassDef) and [unit.imports.web_name(b) for b in found.bases] == ["StreamingResponse"]:
        return "raw", media_of(found)
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, ENDING)


def annotated_item(returns: ast.expr | None) -> tuple[ast.expr | None, bool]:
    if returns is None:
        return None, False
    given = unquoted(returns)
    if isinstance(given, ast.Subscript) and leaf(given.value) in ITERABLES:
        return subscripts(given)[0], True
    if isinstance(given, ast.Name | ast.Attribute) and leaf(given) in ITERABLES:
        return None, True
    shown = "`Iterable[Item]`, `AsyncIterable[Item]`, `Iterator[Item]`, `Generator[Item, None, None]` or none"
    raise error_at(returns, Code.INVALID_TYPE_FORM, f"a route that yields is annotated {shown}")


def streaming_of(node: Function, explicit: ast.expr | None, modeled: bool, unit: Unit) -> Streaming | None:
    if not generator_route(node):
        return None
    kind, media = stream_class(explicit, unit)
    item, annotated = annotated_item(node.returns)
    event = item is not None and leaf(item) == EVENT_CLASS
    typed = kind != "raw" and annotated and not modeled and not event
    return Streaming(kind, media, item, typed)


def chunk_text(stream: Streaming) -> str | None:
    if stream.kind != "raw":
        return "str"
    return None if stream.item is None else tree_text(stream.item)


class Framing(Transformer):
    def __init__(self, stream: Streaming, flags: int) -> None:
        self.stream = stream
        self.flags = flags

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        return node

    def visit_YieldFrom(self, node: ast.YieldFrom) -> ast.expr:
        raise error_at(
            node,
            Code.UNSUPPORTED_SYNTAX,
            "a route that yields items takes `yield from` as a statement, so each item is written as a line",
            help_only("write `for item in source: yield item`"),
        )

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        if not isinstance(node.value, ast.YieldFrom):
            self.generic_visit(node)
            return node
        part = store_name(PART, node)
        step = placed(ast.Expr(placed(ast.Yield(self.frame(loaded(PART, node))), node)), node)
        return placed(ast.For(part, node.value.value, [step], []), node)

    def visit_Yield(self, node: ast.Yield) -> ast.Yield:
        if node.value is None or is_none(node.value):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a route that yields items yields a value each time")
        node.value = self.frame(node.value)
        return node

    def frame(self, value: ast.expr) -> ast.expr:
        if called_name(value) == EVENT:
            if self.stream.kind != "sse":
                raise error_at(value, Code.UNSUPPORTED_SYNTAX, "a `ServerSentEvent` goes with `EventSourceResponse`")
            return value
        line = self.line(value)
        if self.stream.kind == "sse":
            return called("$sse_data", [line], value)
        return placed(ast.BinOp(line, ast.Add(), placed(ast.Constant("\n"), value)), value)

    def line(self, value: ast.expr) -> ast.expr:
        if not self.stream.typed:
            return intrinsic_call("line", [value, placed(ast.Constant(0), value)], value)
        shown = tree_text(self.stream.item) if self.stream.item is not None else ""
        details = [placed(ast.Constant(part), value) for part in (shown, self.flags)]
        return intrinsic_call("line_typed", [value, *details], value)


def parameter_names(node: Function) -> list[str]:
    return [a.arg for a in fixed_parameters(node.args)]


def generator_copy(node: Function, spec: RouteSpec, index: int) -> Function:
    stream = spec.stream
    assert stream is not None
    gen = copied(node)
    gen.name = f"{GEN}{index}"
    gen.decorator_list = []
    gen.body = gen.body[1:] if len(gen.body) > 1 and is_docstring(gen.body[0]) else gen.body
    if stream.kind != "raw":
        gen.body = replaced_in(gen.body, Framing(stream, spec.flags.bits))
    kind = "AsyncIterator" if isinstance(node, ast.AsyncFunctionDef) else "Iterator"
    chunk = chunk_text(stream)
    gen.returns = None if chunk is None else parsed_at(f"{kind}[{chunk}]", node)
    return gen


def streamed_handler(node: Function, spec: RouteSpec, index: int, ping_ms: int) -> Function:
    stream = spec.stream
    assert stream is not None
    keywords = [placed(ast.keyword(name, loaded(name, node)), node) for name in parameter_names(node)]
    source = placed(ast.Call(loaded(f"{GEN}{index}", node), [], keywords), node)
    status = placed(ast.Constant(spec.route.status_code), node)
    rest = [status, placed(ast.Constant(stream.media), node), placed(ast.Constant(None), node)]
    waits = isinstance(node, ast.AsyncFunctionDef)
    made = collected(source, rest, waits, source, ping_ms if stream.kind == "sse" else None)
    handler = copy.copy(node)
    handler.args = copied(node.args)
    handler.body = [placed(ast.Return(made), node)]
    handler.decorator_list = []
    handler.returns = None
    return handler


def streamed_route(node: Function, spec: RouteSpec, index: int, ping_ms: int) -> tuple[Function, Function]:
    return generator_copy(node, spec, index), streamed_handler(node, spec, index, ping_ms)


class Led(Transformer):
    def __init__(self, request: str) -> None:
        self.request = request

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        if not isinstance(node.value, ast.Call) or called_name(node.value) not in SENDS:
            return node
        lead = intrinsic_call("lead", [loaded(self.request, node), loaded(LEAD, node)], node)
        return [node, placed(ast.Expr(lead), node)]


def take_lead(handler: Function) -> None:
    handler.body = replaced_in(handler.body, Led(handler.args.args[0].arg))
    handler.args.args.append(placed(ast.arg(LEAD, parsed_at("own[WebResponse]", handler)), handler))
