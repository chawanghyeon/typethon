import ast
from collections.abc import Callable

from typethon.diagnostics.errors import (
    Applicability,
    Code,
    CompileError,
    Fix,
    InternalError,
    error_at,
    help_only,
    replaced,
    span_of,
)
from typethon.middle.program import CallTarget, Extern, Func, FunctionValue, Intrinsic, WebSite
from typethon.middle.types import (
    BOOL,
    BYTES,
    DECIMAL,
    EXCEPTION,
    INT,
    JSON_VALUE,
    JSONV,
    NONE,
    STR,
    UUID,
    ClassT,
    CoroT,
    DictT,
    EnumT,
    IterT,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    UnionT,
    json_native,
    json_shaped,
    present,
    show,
    temporal,
)
from typethon.syntax.astutil import (
    called,
    calls_hidden,
    fixed_parameters,
    hidden_name,
    impure,
    int_literal,
    named,
    parsed_at,
    placed,
    string_literal,
)
from typethon.typeck.choices import Again
from typethon.typeck.context import CheckContext
from typethon.web.handlers import HANDLER

HIDDEN = "$web_"
NATIVE_KINDS = "dict, list, str, int, float, bool and None values"
MIXED = (Code.MISMATCHED_TYPES, Code.OPTIONAL_VALUE, Code.MISSING_ANNOTATION)
RESPONSE = ClassT("WebResponse")
STREAM, INNER = CoroT("asyncio.stream", NONE), CoroT("asyncio.inner", NONE)
JSON_DISPLAYS: dict[type, Type] = {ast.Dict: DictT(STR, JSONV), ast.List: ListT(JSONV)}
SIMPLE: dict[str, tuple[list[Type | None], Type]] = {
    "match": ([None], INT),
    "scope": ([None], INT),
    "allowed": ([None, INT], STR),
    "body": ([None, INT], BOOL),
    "limits": ([None, INT, INT, INT, INT, BOOL], BOOL),
    "refusal": ([None], INT),
    "count": ([None], INT),
    "errors": ([None], STR),
    "body_json": ([None], STR),
    "invalid": ([None], NONE),
    "http_response": ([None, INT, STR, STR], NONE),
    "server_error": ([None, EXCEPTION], NONE),
    "part": ([None, INT], STR),
    "port": ([None], INT),
    "pairs": ([None, INT], INT),
    "pair": ([None, INT, INT, BOOL], STR),
    "phrase": ([INT], STR),
    "plain": ([STR], STR),
    "size": ([STR], INT),
    "refused": ([None], STR),
    "answered": ([None], BOOL),
    "touch": ([None], NONE),
    "touched": ([None], BOOL),
    "started": ([], NONE),
    "date": ([INT], STR),
    "quote_text": ([STR], STR),
    "item": ([STR, STR], STR),
    "has": ([STR, STR], BOOL),
    "get": ([STR, STR, STR], STR),
    "key": ([STR, INT], STR),
    "value": ([STR, INT], STR),
    "alike": ([STR, STR], BOOL),
    "less": ([STR, STR], BOOL),
    "truthy": ([STR], BOOL),
    "repr": ([STR], STR),
    "tupled": ([STR, INT], STR),
    "joined": ([STR, STR, STR], STR),
    "edit": ([STR, STR, STR, INT], STR),
    "dumps": ([STR, INT, BOOL, BOOL], STR),
    "loads": ([STR], STR),
    "file_size": ([STR], INT),
    "file_etag": ([STR], STR),
    "file_date": ([STR], STR),
    "file_range": ([STR, INT, INT], BYTES),
    "mime_of": ([STR], STR),
    "quote_path": ([STR], STR),
    "random_hex": ([INT], STR),
    "static_lookup": ([STR, STR, BOOL], STR),
    "http_seconds": ([STR], INT),
    "reply_status": ([None], INT),
    "reply_body": ([None], BYTES),
    "reply_clear": ([None], NONE),
    "ws_open": ([None], INT),
    "ws_state": ([INT], INT),
    "ws_ended": ([INT], BOOL),
    "ws_take": ([INT], INT),
    "ws_text": ([INT], STR),
    "ws_bytes": ([INT], BYTES),
    "ws_code": ([INT], INT),
    "ws_reason": ([INT], STR),
    "ws_header": ([INT, BYTES, BYTES], NONE),
    "ws_accept": ([INT, STR], INT),
    "ws_send_text": ([INT, STR], INT),
    "ws_send_bytes": ([INT, BYTES], INT),
    "ws_close": ([INT, INT, STR], INT),
    "ws_abort": ([None, INT, STR], NONE),
    "ws_ctx": ([INT], INT),
    "ws_is": ([None], BOOL),
    "ws_refuse": ([None, STR], NONE),
    "ws_fail": ([None, EXCEPTION], NONE),
    "stream_open": ([None], STREAM),
    "stream_put": ([None, BYTES], STREAM),
    "stream_end": ([None], STREAM),
    "stream_ping": ([None, INT], NONE),
    "is_gone": ([None], BOOL),
    "run_inner": ([None], INNER),
    "ran": ([None], BOOL),
    "waiting": ([None], BOOL),
    "settled": ([None], STREAM),
    "deliver": ([None], NONE),
    "sent": ([None], BOOL),
}


def reshapable(got: Type, wanted: Type) -> bool:
    if got == wanted:
        return True
    if isinstance(wanted, UnionT):
        return any(reshapable(got, member) for member in wanted.members)
    if isinstance(wanted, OptT):
        return reshapable(got.inner if isinstance(got, OptT) else got, wanted.inner)
    if isinstance(wanted, ClassT):
        return isinstance(got, ClassT) or (isinstance(got, DictT) and got.key == STR)
    return reshapable_items(got, wanted)


def reshapable_items(got: Type, wanted: Type) -> bool:
    if isinstance(wanted, ListT) and isinstance(got, ListT):
        return reshapable(got.elem, wanted.elem)
    if isinstance(wanted, DictT) and isinstance(got, DictT):
        return got.key == wanted.key and reshapable(got.value, wanted.value)
    return False


def constant_none(at: ast.expr) -> ast.expr:
    return placed(ast.Constant(None), at)


def text_of(e: ast.expr) -> str:
    text = string_literal(e)
    assert text is not None
    return text


def number_of(e: ast.expr) -> int:
    number = int_literal(e)
    assert number is not None
    return number


class WebCalls(CheckContext):
    calls: dict[ast.Call, CallTarget]
    web_sites: list[WebSite]

    def typed_argument(self, a: ast.expr, t: Type | None, mode: Mode, i: int, what: str) -> Type:
        route = self.funcs.get(what.strip("`"))
        if route is None or not route.name.startswith(HANDLER):
            return super().typed_argument(a, t, mode, i, what)
        got = self.expr(a, t, mode)
        if t is not None and got != t:
            raise self.undelivered(route, route.params[i].name, t, got)
        return got

    def undelivered(self, route: Func, name: str, wanted: Type, got: Type) -> CompileError:
        arg = next(n for n in fixed_parameters(route.node.args) if n.arg == name)
        at = arg if arg.annotation is None else arg.annotation
        fix = None if arg.annotation is None else self.declare_fix(arg.annotation, got)
        message = f"`{name}` is declared {show(wanted)}, but FastAPI gives it {show(got)}"
        return error_at(at, Code.INVALID_ARGUMENT_TYPE, message, fix)

    def declare_fix(self, annotation: ast.expr, got: Type) -> Fix:
        return Fix(f"declare it `{show(got)}`", Applicability.UNSAFE, (replaced(annotation, show(got)),))

    def is_web_call(self, e: ast.Call) -> bool:
        return calls_hidden(e, HIDDEN)

    def web_call(self, e: ast.Call, expected: Type | None) -> Type:
        name = hidden_name(e, HIDDEN)
        if name in SIMPLE:
            self.calls[e] = Extern(f"tt_web_{name}")
            return self.read_args(e, name, SIMPLE[name])
        return getattr(self, f"web_{name}")(e, expected)

    def site(self, e: ast.Call, site: WebSite, given: list[ast.expr]) -> None:
        self.arguments[e] = given
        self.calls[e] = Extern(f"tt_web_{site.kind}_{len(self.web_sites)}")
        self.web_sites.append(site)

    def web_type(self, e: ast.expr) -> Type | None:
        text = text_of(e)
        if not text:
            return None
        return self.resolve(parsed_at(text, e), allow_none=True)

    def web_request(self, e: ast.Call) -> ast.expr:
        self.expr(e.args[0], None, Mode.READ)
        return e.args[0]

    def web_given(self, e: ast.Call, expected: Type | None) -> Type:
        self.site(e, WebSite("given", number_of(e.args[1]), BOOL), [self.web_request(e)])
        return BOOL

    def web_read(self, e: ast.Call, expected: Type | None) -> Type:
        if expected is None:
            raise InternalError("a route reads a parameter into a variable without a type")
        self.site(e, WebSite("read", number_of(e.args[1]), expected), [self.web_request(e)])
        return expected

    def result_of(self, e: ast.expr) -> Type:
        func = self.funcs.get(text_of(e))
        if func is None:
            raise InternalError(f"a route names `{text_of(e)}`, which is no function")
        self.settled(func, e)
        if isinstance(func.ret, IterT):
            return func.ret.item
        return func.ret.result if isinstance(func.ret, CoroT) else func.ret

    def web_unset(self, e: ast.Call, expected: Type | None) -> Type:
        if e.args:
            expected = self.result_of(e.args[0])
        if expected is None:
            raise InternalError("a route leaves a variable without a type unset")
        self.site(e, WebSite("unset", 0, expected), [])
        return expected

    def freeze(self, e: ast.expr) -> None:
        self.only_read.add(e)
        if isinstance(e, ast.IfExp):
            self.freeze(e.body)
            self.freeze(e.orelse)

    def described(self, e: ast.expr, annotation: ast.expr, lenient: bool = False) -> Type:
        wanted = self.web_type(annotation)
        self.freeze(e)
        got = self.expr(e, wanted, Mode.READ)
        fits = got in (wanted, RESPONSE) or (lenient and wanted is not None and reshapable(got, wanted))
        if wanted is not None and not fits:
            if reshapable(got, wanted) and self.current().name not in self.module.modes.reshaped:
                self.module.modes.reshaped.add(self.current().name)
                raise CompileError()
            raise error_at(e, Code.INVALID_RETURN_TYPE, f"the route must return {show(wanted)}, got {show(got)}")
        return got

    def answered(self, e: ast.Call, kind: str, t: Type, given: list[ast.expr], details: list[ast.expr]) -> Type:
        k, model, _ = details
        self.site(e, WebSite(kind, number_of(k), t, self.web_type(model)), given)
        return NONE

    def web_respond(self, e: ast.Call, expected: Type | None) -> Type:
        _, value, annotation, *details = e.args
        request, t = self.web_request(e), self.described(value, annotation, number_of(details[2]) == 1)
        return self.answered(e, "respond", t, [request, value], details)

    def web_text(self, e: ast.Call, expected: Type | None) -> Type:
        _, value, *details = e.args
        request = self.web_request(e)
        self.expr(value, STR, Mode.READ)
        return self.answered(e, "text", STR, [request, value], details)

    def web_empty(self, e: ast.Call, expected: Type | None) -> Type:
        _, *details = e.args
        return self.answered(e, "empty", NONE, [self.web_request(e)], details)

    def web_send(self, e: ast.Call, expected: Type | None) -> Type:
        _, response = e.args
        if self.expr(response, RESPONSE, Mode.READ) != RESPONSE:
            raise error_at(response, Code.INVALID_RETURN_TYPE, "an exception handler returns a response")
        self.site(e, WebSite("send", 0, RESPONSE), [self.web_request(e), response])
        return NONE

    def web_merge(self, e: ast.Call, expected: Type | None) -> Type:
        _, response, k = e.args
        self.expr(response, RESPONSE, Mode.READ)
        self.site(e, WebSite("merge", number_of(k), RESPONSE), [self.web_request(e), response])
        return NONE

    def web_json(self, e: ast.Call, expected: Type | None) -> Type:
        self.freeze(e.args[0])
        [t] = self.args(e, [(None, Mode.READ)], "json")
        self.site(e, WebSite("json", 0, t), e.args)
        return STR

    def web_dump(self, e: ast.Call, expected: Type | None) -> Type:
        return self.dumped(e, "dump")

    def web_fielded(self, e: ast.Call, expected: Type | None) -> Type:
        return self.dumped(e, "fielded")

    def dumped(self, e: ast.Call, kind: str) -> Type:
        value, annotation = e.args
        self.site(e, WebSite(kind, 0, self.described(value, annotation)), [value])
        return STR

    def web_line_typed(self, e: ast.Call, expected: Type | None) -> Type:
        value, annotation, flags, lenient = e.args
        t = self.described(value, annotation, number_of(lenient) == 1)
        self.site(e, WebSite("line_typed", number_of(flags), t), [value])
        return STR

    def web_line(self, e: ast.Call, expected: Type | None) -> Type:
        value, event = e.args
        self.freeze(value)
        t = self.expr(value, None, Mode.READ)
        self.site(e, WebSite("line", number_of(event), t), [value])
        return STR

    def web_request_json(self, e: ast.Call, expected: Type | None) -> Type:
        t = expected or JSONV
        self.site(e, WebSite("request", 0, t), [self.web_request(e)])
        return t

    def web_encoded(self, e: ast.Call, expected: Type | None) -> Type:
        [t] = self.args(e, [(None, Mode.READ)], "encoded")
        if t not in (STR, BYTES):
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"the content is str or bytes, got {show(t)}")
        self.site(e, WebSite("encoded", 0, t), e.args)
        return BYTES

    def web_ws_wait(self, e: ast.Call, expected: Type | None) -> Type:
        self.args(e, [(INT, Mode.READ)], "ws_wait")
        self.calls[e] = Extern("tt_web_ws_wait")
        return CoroT("asyncio.ws", NONE)

    def web_ws_json(self, e: ast.Call, expected: Type | None) -> Type:
        if expected is None:
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                "the JSON of a websocket message is read as the type of the variable that receives it",
                help_only("write `data: dict[str, str] = await websocket.receive_json()`"),
            )
        self.expr(e.args[0], STR, Mode.READ)
        self.site(e, WebSite("ws_json", 0, expected), [e.args[0]])
        return expected

    def web_copy(self, e: ast.Call, expected: Type | None) -> Type:
        shape = None if self.any_held(e.args[0]) is None else JSONV
        [t] = self.args(e, [(shape, Mode.READ)], "copy")
        self.calls[e] = Intrinsic.COPY
        return t

    def web_encode(self, e: ast.Call, expected: Type | None) -> Type:
        [t] = self.args(e, [(None, Mode.READ)], "encode")
        if JSON_VALUE not in self.classes or json_native(t) or not json_shaped(t, self.record_names()):
            self.calls[e] = Intrinsic.COPY
            return t
        return self.to_json(e, t)

    def to_json(self, e: ast.Call, t: Type) -> Type:
        self.site(e, WebSite("to_json", 0, t), e.args)
        return JSONV

    def web_native(self, e: ast.Call, expected: Type | None) -> Type:
        shape = JSONV if e.args and type(e.args[0]) in JSON_DISPLAYS else None
        self.arguments[e] = e.args[:1]
        [t] = self.args(e, [(shape, Mode.READ)], "native")
        if not json_native(t):
            message = f"`json.dumps` writes {NATIVE_KINDS}; CPython raises TypeError for {show(t)}"
            if len(e.args) > 1:
                message = f"`json.dumps` writes {NATIVE_KINDS}, and `default` gives {show(t)}"
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, message)
        self.site(e, WebSite("to_json", 0, t), e.args[:1])
        return JSONV

    def web_default(self, e: ast.Call, expected: Type | None) -> Type:
        value, default = e.args
        again = self.bindings.copied(value)
        t = self.expr(value, None, Mode.READ)
        if json_native(t):
            self.site(e, WebSite("to_json", 0, t), [value])
            return JSONV
        optional = isinstance(t, OptT) and not impure(value)
        if not self.default_takes(t.inner if optional and isinstance(t, OptT) else t):
            message = f"`default` of `json.dumps` is called for one object, and this is {show(t)}"
            advice = "write its items in the call, as `[x for x in items]`, or an enum member as `member.value`"
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message, help_only(advice))
        given: ast.expr = placed(ast.Call(default, [again], []), e)
        if isinstance(default, FunctionValue):
            given = placed(ast.Call(ast.Name(default.func), [*default.captures, again], []), e)
        if named(default, ("list",)) and isinstance(t, SetT):
            self.expr(again, None, Mode.READ)
            given = self.listed_over(again, t, "list")
        if optional:
            test = placed(ast.Compare(self.bindings.copied(again), [ast.IsNot()], [constant_none(e)]), e)
            given = placed(ast.IfExp(test, given, constant_none(e)), e)
        return self.rewritten_call(e, called(f"{HIDDEN}native", [given, default], e))

    def default_takes(self, t: Type) -> bool:
        if isinstance(t, EnumT):
            enum = self.enums[t.name]
            return not (enum.mixin or enum.prints_value)
        if isinstance(t, ClassT):
            return t != JSONV and not self.classes[t.name].typed and not t.name.startswith("_")
        return temporal(t) or t in (BYTES, DECIMAL, UUID) or isinstance(t, SetT) or self.is_path(t)

    def loosened(self, e: ast.expr) -> bool:
        return span_of(e) in self.choices.loose - self.choices.strict

    def loosen(self, e: ast.expr) -> None:
        made, span = self.choices, span_of(e)
        if JSON_VALUE not in self.classes or span in made.strict:
            return
        (made.strict if span in made.loose else made.loose).add(span)
        raise Again()

    def mixed_display(self, e: ast.expr, infer: Callable[[Type | None], Type]) -> Type:
        loose = self.loosened(e)
        try:
            return infer(JSON_DISPLAYS[type(e)] if loose else None)
        except CompileError as error:
            if loose or any(d.code in MIXED for d in error.diagnostics):
                self.loosen(e)
            raise

    def json_hint(self, e: ast.expr, expected: Type | None) -> Type | None:
        return JSON_DISPLAYS.get(type(e), expected) if present(expected) == JSONV else expected

    def json_conversion(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
        if expected is None or use is Mode.INOUT or t == expected or JSON_VALUE not in self.classes:
            return None
        if t == JSONV and present(expected) == JSONV:
            return None
        records = self.record_names()
        if present(expected) == JSONV:
            return self.json_written(e, t, expected, records)
        if t == JSONV and e not in self.hinted and json_shaped(expected, records):
            return self.json_site(e, WebSite("from_json", 0, expected), expected)
        return None

    def record_names(self) -> set[str]:
        return {name for name, c in self.classes.items() if c.dataclass and not c.typed}

    def json_written(self, e: ast.expr, t: Type, expected: Type, records: set[str]) -> Type | None:
        nothing = t == NONE and isinstance(e, ast.Constant) and expected == JSONV
        objects = not (nothing or json_native(t))
        if objects and not json_shaped(t, records):
            return None
        wrap = expected if isinstance(expected, OptT) else None
        return self.json_site(e, WebSite("to_json", int(objects), t, wrap), expected)

    def json_site(self, e: ast.expr, site: WebSite, target: Type) -> Type:
        self.json_calls[e] = self.shared_site(site)
        self.value_reads[e] = target
        return target

    def shared_site(self, site: WebSite) -> Extern:
        if site not in self.web_sites:
            self.web_sites.append(site)
        return Extern(f"tt_web_{site.kind}_{self.web_sites.index(site)}")
