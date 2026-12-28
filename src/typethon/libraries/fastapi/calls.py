import ast
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.errors import Code, InternalError, error_at, help_only
from typethon.libraries.json.calls import NATIVE_KINDS
from typethon.libraries.pydantic.url_types import is_url
from typethon.middle.library import CallCheck, Site
from typethon.middle.types import (
    BOOL,
    BYTES,
    INT,
    JSONV,
    NONE,
    STR,
    TO_ANY,
    ClassT,
    DictT,
    DynT,
    ListT,
    Mode,
    OptT,
    ParamT,
    SetT,
    Type,
    UnionT,
    components,
    json_native,
    members_of,
    present,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import int_literal, string_literal

RESPONSE = ClassT("WebResponse")


def reshapable(got: Type, wanted: Type) -> bool:
    if got == wanted:
        return True
    if isinstance(wanted, UnionT):
        return any(reshapable(got, member) for member in wanted.members)
    if isinstance(wanted, OptT):
        return reshapable(got.inner if isinstance(got, OptT) else got, wanted.inner)
    if isinstance(wanted, ClassT | DynT):
        return isinstance(got, ClassT | DynT) or (isinstance(got, DictT) and got.key == STR)
    return reshapable_items(got, wanted)


def reshapable_items(got: Type, wanted: Type) -> bool:
    if isinstance(wanted, ListT) and isinstance(got, ListT):
        return reshapable(got.elem, wanted.elem)
    if isinstance(wanted, DictT) and isinstance(got, DictT):
        return got.key == wanted.key and reshapable(got.value, wanted.value)
    return False


def text_of(e: ast.expr) -> str:
    text = string_literal(e)
    assert text is not None
    return text


def number_of(e: ast.expr) -> int:
    number = int_literal(e)
    assert number is not None
    return number


def model_of(site: Site, e: ast.expr) -> tuple[Type, ...]:
    text = text_of(e)
    return (site.written_type(text, e),) if text else ()


def request_of(site: Site, e: ast.Call) -> ast.expr:
    site.expr(e.args[0], None, Mode.READ)
    return e.args[0]


def handed(site: Site, e: ast.Call, name: str, given: list[ast.expr], *k: int, types: tuple[Type, ...] = ()) -> None:
    site.arguments[e] = given
    site.derive(e, name, *k, types=types)


def wanted_by(expected: Type | None, what: str) -> Type:
    if expected is None:
        raise InternalError(f"a route {what} a variable without a type")
    return expected


def given(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    handed(site, e, name, [request_of(site, e)], number_of(e.args[1]))
    return BOOL


def read(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    t = wanted_by(expected, "reads a parameter into")
    handed(site, e, name, [request_of(site, e)], number_of(e.args[1]))
    return t


def unset(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    t = site.result_of(text_of(e.args[0]), e.args[0]) if e.args else wanted_by(expected, "leaves unset")
    handed(site, e, name, [])
    return t


def described(site: Site, e: ast.expr, model: tuple[Type, ...], lenient: bool = False) -> Type:
    site.freeze(e)
    if not model:
        return site.expr(e, None, Mode.READ)
    [wanted] = model
    got = site.expr(e, wanted, Mode.READ)
    if got in (wanted, RESPONSE) or (lenient and reshapable(got, wanted)):
        return got
    raise error_at(e, Code.INVALID_RETURN_TYPE, f"the route must return {show(wanted)}, got {show(got)}")


def answered(site: Site, e: ast.Call, name: str, given: list[ast.expr], details: list[ast.expr]) -> Type:
    k, model, _ = details
    handed(site, e, name, given, number_of(k), types=model_of(site, model))
    return NONE


def respond(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, value, annotation, *details = e.args
    request = request_of(site, e)
    described(site, value, model_of(site, annotation), number_of(details[2]) == 1)
    return answered(site, e, name, [request, value], details)


def text(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, value, *details = e.args
    request = request_of(site, e)
    site.expr(value, STR, Mode.READ)
    return answered(site, e, name, [request, value], details)


def empty(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    return answered(site, e, name, [request_of(site, e)], e.args[1:])


def send(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, response = e.args
    if site.expr(response, RESPONSE, Mode.READ) != RESPONSE:
        raise error_at(response, Code.INVALID_RETURN_TYPE, "an exception handler returns a response")
    handed(site, e, name, [request_of(site, e), response])
    return NONE


def merge(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, response, k = e.args
    site.expr(response, RESPONSE, Mode.READ)
    handed(site, e, name, [request_of(site, e), response], number_of(k))
    return NONE


def written(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.freeze(e.args[0])
    site.args(e, [(None, Mode.READ)], "json")
    site.derive(e, name)
    return STR


def key(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    t = described(site, e.args[0], ())
    held = [m for m in members_of(present(t) or t) if m != JSONV]
    if any((isinstance(m, ClassT | DynT) and not is_url(m)) or components(m) for m in held):
        message = f"a key of a JSON object is a text, a number, a date, a URL or an enum, got {show(t)}"
        raise error_at(e.args[0], Code.INVALID_KEY_TYPE, message)
    handed(site, e, name, [e.args[0]])
    return STR


def unwritten(site: Site, t: Type) -> Type | None:
    if isinstance(t, ParamT):
        return None
    if isinstance(t, SetT | DynT) or (t != BYTES and site.alone(t)):
        return t
    return next((found for part in components(t) if (found := unwritten(site, part)) is not None), None)


def plain(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.freeze(e.args[0])
    [t] = site.args(e, [(None, Mode.READ)], "json")
    found = unwritten(site, t)
    if found is not None:
        raise error_at(
            e.args[0],
            Code.INVALID_ARGUMENT_TYPE,
            f"this JSON takes {NATIVE_KINDS}, not {show(found)}",
            help_only(f"write `jsonable_encoder({source_text(e.args[0])})`, from `fastapi.encoders`"),
        )
    site.derive(e, "web_json")
    return STR


def dumped(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, annotation, lenient = e.args
    model = model_of(site, annotation)
    described(site, value, model, number_of(lenient) == 1)
    handed(site, e, name, [value], types=model)
    return STR


def typed_line(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, annotation, flags = e.args
    described(site, value, model_of(site, annotation))
    handed(site, e, name, [value], number_of(flags))
    return STR


def holds_open(t: Type) -> bool:
    return isinstance(t, DynT) or any(holds_open(part) for part in components(t))


def line(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, event = e.args
    t = described(site, value, ())
    if holds_open(t):
        raise error_at(
            value,
            Code.INVALID_ARGUMENT_TYPE,
            f"FastAPI writes the fields of the class this {show(t)} really is, which its type does not name",
            help_only(f"write `raw_data={source_text(value)}.model_dump_json()`, or give the class itself")
            if number_of(event) == 1
            else help_only("name the item in the result type, as `-> AsyncIterable[Animal]`"),
        )
    handed(site, e, name, [value], number_of(event))
    return STR


def request_json(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    handed(site, e, name, [request_of(site, e)])
    return expected or JSONV


def encoded(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    [t] = site.args(e, [(None, Mode.READ)], "encoded")
    if t == JSONV:
        t = site.expr(e.args[0], STR, Mode.READ)
    if t not in (STR, BYTES):
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"the content is str or bytes, got {show(t)}")
    site.derive(e, name)
    return BYTES


def message_json(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    if expected is None:
        raise error_at(
            e,
            Code.MISSING_ANNOTATION,
            "the JSON of a websocket message is read as the type of the variable that receives it",
            help_only("write `data: dict[str, str] = await websocket.receive_json()`"),
        )
    site.expr(e.args[0], STR, Mode.READ)
    handed(site, e, name, [e.args[0]])
    return expected


def encode(site: Site, e: ast.Call, expected: Type | None) -> Type:
    [t] = site.args(e, [(None, Mode.READ)], "encode")
    if unwritten(site, t) is None and (json_native(t) or not site.json_objects(t)):
        site.intrinsic(e, "copy")
        return t
    site.derive(e, TO_ANY)
    return JSONV


def serve(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.args(e, [(STR, Mode.READ), (INT, Mode.READ), (BOOL, Mode.READ), (BOOL, Mode.READ)], "`uvicorn.run`")
    site.derive(e, name)
    return INT


CHECKS: dict[str, Callable[[str, Site, ast.Call, Type | None], Type]] = {
    "given": given,
    "read": read,
    "unset": unset,
    "respond": respond,
    "text": text,
    "empty": empty,
    "send": send,
    "lead": send,
    "serve": serve,
    "merge": merge,
    "json": written,
    "key": key,
    "dump_key": key,
    "fielded_key": key,
    "dump": dumped,
    "fielded": dumped,
    "line_typed": typed_line,
    "line": line,
    "request_json": request_json,
    "encoded": encoded,
    "ws_json": message_json,
}


def check_of(kind: str) -> CallCheck:
    return partial(CHECKS[kind], f"web_{kind}")
