import ast
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from typethon.libraries.fastapi.names import intrinsic_call
from typethon.libraries.fastapi.params import Function, is_mutable
from typethon.libraries.fastapi.stream import (
    Inlining,
    Placement,
    asynced,
    expansion,
    live_parts,
    placement_of,
    poured_after,
    prepared,
)
from typethon.libraries.fastapi.web_model import ModelFlags, ParamKind, RouteParam, RouteSpec
from typethon.middle.natives import COPIED
from typethon.syntax.annotation_parts import WRITTEN_TYPE, subscripts, union_parts, unquoted
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import parsed_at, placed, tree_text
from typethon.syntax.contracts import mode_of
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import blank, is_none, named, plain_items, string_literal
from typethon.syntax.flow import falls_through
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import called, joined_text, loaded, subscripted
from typethon.syntax.scopes import bound_names, parameter_names
from typethon.syntax.statements import OwnStatements, assigned_target, replaced_in, undocumented
from typethon.syntax.walk import copied, walk

HANDLER = "$handler"
REQUEST = "$request"
GIVEN = (ParamKind.REQUEST, ParamKind.RESPONSE, ParamKind.BACKGROUND, ParamKind.SCOPES, ParamKind.WEBSOCKET)
UNTYPED = ("dict", "list", "Any", "object", "tuple", "set")
LITERALS = {"str": str, "int": int, "bool": bool}
Part = ast.expr | str


def literal_node(value: str | int | None, at: ast.AST) -> ast.Constant:
    return placed(ast.Constant(value), at)


def type_node(ann: ast.expr | None, at: ast.AST) -> ast.Constant:
    made = literal_node("" if ann is None else tree_text(ann), at)
    vars(made)[WRITTEN_TYPE] = copied(ann) if ann is not None else None
    return made


def separated(items: list[list[Part]]) -> list[Part]:
    return [part for i, item in enumerate(items) for part in ([",", *item] if i else item)]


def generic(ann: ast.expr | None, name: str, count: int) -> list[ast.expr] | None:
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == name:
        parts = subscripts(ann)
        return parts if len(parts) == count else None
    return None


def written_keys(e: ast.Dict) -> bool:
    texts = [string_literal(k) for k in e.keys if k is not None and string_literal(k) is not None]
    return len(set(texts)) == len(e.keys) or (len(e.keys) == 1 and e.keys[0] is not None)


class JsonText:
    def __init__(self, ann: ast.expr | None, python: bool, explicit: bool = False, lenient: bool = False) -> None:
        self.ann = None if ann is None else unquoted(ann)
        self.python = python
        self.kind = "fielded" if explicit else "dump"
        self.lenient = int(lenient)
        self.none = "null" if python or explicit else "None"

    def leaf(self, e: ast.expr, ann: ast.expr | None) -> list[Part]:
        e = kept_items(e)
        if self.python:
            return [intrinsic_call("json", [e], e)]
        return [intrinsic_call(self.kind, [e, type_node(ann, e), literal_node(self.lenient, e)], e)]

    def literal(self, e: ast.Constant, ann: ast.expr | None) -> bool:
        if ann is None:
            finite = isinstance(e.value, float) and math.isfinite(e.value)
            return isinstance(e.value, str | int | None) or (self.python and finite)
        return isinstance(ann, ast.Name) and type(e.value) is LITERALS.get(ann.id)

    def parts(self, e: ast.expr, ann: ast.expr | None) -> list[Part]:
        ann = None if untyped(ann) else ann
        if isinstance(e, ast.Constant) and self.literal(e, ann):
            return [json.dumps(e.value, ensure_ascii=False)]
        if isinstance(e, ast.Dict) and written_keys(e):
            pair = generic(ann, "dict", 2)
            if ann is None or (pair is not None and tree_text(pair[0]) == "str"):
                return self.pairs(e, pair)
        items = plain_items(e) if isinstance(e, ast.List) else None
        if items is not None:
            item = generic(ann, "list", 1)
            if ann is None or item is not None:
                return ["[", *separated([self.parts(x, item[0] if item else None) for x in items]), "]"]
        return self.leaf(e, ann)

    def key(self, e: ast.expr, ann: ast.expr | None) -> list[Part]:
        if string_literal(e) is not None or ann is not None:
            return self.parts(e, ann)
        if isinstance(e, ast.Constant) and self.literal(e, None):
            return [json.dumps(self.none if e.value is None else json.dumps(e.value))]
        kind = "key" if self.python else f"{self.kind}_key"
        return [called("$text_as_key", [intrinsic_call(kind, [e], e), literal_node(self.none, e)], e)]

    def pairs(self, e: ast.Dict, pair: list[ast.expr] | None) -> list[Part]:
        key_type, value_type = pair or (None, None)
        pairs = [
            [*self.key(k, key_type), ":", *self.parts(v, value_type)]
            for k, v in zip(e.keys, e.values, strict=True)
            if k is not None
        ]
        return ["{", *separated(pairs), "}"]

    def text(self, e: ast.expr) -> ast.expr:
        return joined_text(self.parts(e, self.ann), e)


class NativeJson(JsonText):
    def __init__(self) -> None:
        super().__init__(None, True)

    def leaf(self, e: ast.expr, ann: ast.expr | None) -> list[Part]:
        return [intrinsic_call("plain", [kept_items(e)], e)]


def kept_items(e: ast.expr) -> ast.expr:
    if isinstance(e, ast.ListComp | ast.SetComp) and isinstance(e.elt, ast.Name | ast.Attribute):
        e.elt = called(COPIED, [e.elt], e.elt)
    if isinstance(e, ast.DictComp) and isinstance(e.value, ast.Name | ast.Attribute):
        e.value = called(COPIED, [e.value], e.value)
    return e


def composed(e: ast.expr) -> bool:
    return isinstance(e, ast.Dict | ast.List)


def spec_model(spec: RouteSpec) -> ast.expr | None:
    return None if spec.model is None or untyped(spec.model) else spec.model


def untyped(ann: ast.expr | None) -> bool:
    return named(ann, UNTYPED)


def mentions(ann: ast.expr | None, names: set[str]) -> bool:
    return ann is not None and any(named(n, names) for n in walk(ann))


def beside_response(ann: ast.expr) -> ast.expr | None:
    parts = union_parts(ann)
    if parts is None:
        return None if named(ann, ("WebResponse",)) else ann
    left, right = map(beside_response, parts)
    return placed(ast.BinOp(left, ast.BitOr(), right), ann) if left and right else left or right


class RouteReturns(OwnStatements):
    def __init__(self, spec: RouteSpec, k: int, returns: ast.expr | None, models: set[str]) -> None:
        self.spec = spec
        self.k = k
        self.placing = Placement()
        self.streams = 0
        self.pour: list[ast.stmt] = []
        self.request = REQUEST
        self.python = spec.python = spec.stream is None and (spec.unmodeled or (returns is None and spec.model is None))
        spec.flags = ModelFlags() if self.python else spec.flags
        either = mentions(returns, {"WebResponse"}) and not named(returns, ("WebResponse",))
        if either and returns is not None:
            returns = None if spec.unmodeled else beside_response(returns)
        self.returns = None if untyped(returns) else returns
        self.model = spec_model(spec)
        remodeled = self.model is not None and (
            self.returns is None or tree_text(self.model) != tree_text(self.returns)
        )
        self.lenient = mentions(self.returns, models)
        self.model = self.model or (self.returns if self.lenient else None)
        self.plain = spec.response_class == "JSONResponse" and spec.flags.plain and not remodeled and not spec.style

    def streamed(self, node: ast.Return, wrap: bool) -> list[ast.stmt]:
        live = live_parts(node.value)
        assert live is not None
        self.streams += 1
        first, pour = expansion(live, self.streams, self.request, wrap, node)
        self.pour = pour or self.pour
        return first

    def visit_Return(self, node: ast.Return) -> list[ast.stmt]:
        if node in self.placing.inline or node is self.placing.wrapped:
            return self.streamed(node, node is self.placing.wrapped)
        value = node.value
        if value is None or is_none(value):
            return [*self.empty(node), placed(ast.Return(None), node)]
        return [placed(ast.Expr(self.answer(value)), node), placed(ast.Return(None), node)]

    def details(self, at: ast.AST) -> list[ast.expr]:
        return [literal_node(self.k, at), type_node(self.model, at), literal_node(int(self.lenient), at)]

    def answer(self, value: ast.expr) -> ast.Call:
        request = loaded(self.request, value)
        if self.plain and composed(value):
            text = JsonText(self.returns, self.python, self.spec.explicit, self.lenient).text(value)
            return intrinsic_call("text", [request, text, *self.details(value)], value)
        context = self.returns if self.returns is not None else spec_model(self.spec) if blank(value) else None
        return intrinsic_call(
            "respond", [request, kept_items(value), type_node(context, value), *self.details(value)], value
        )

    def empty(self, at: ast.AST) -> list[ast.stmt]:
        call = intrinsic_call("empty", [loaded(self.request, at), *self.details(at)], at)
        return [placed(ast.Expr(call), at)]


def handler_annotation(ann: ast.expr, p: RouteParam) -> ast.expr:
    if mode_of(ann) is not None or (p.depends is not None and not p.depends.yields):
        return ann
    return subscripted("inout" if p.depends is not None else "own", ann)


@dataclass
class Handling:
    models: set[str]
    live: bool = False
    defs: Mapping[str, ast.AST] = field(default_factory=dict)
    streams: bool = False
    inlined: set[str] = field(default_factory=set)
    typed: Mapping[str, str] = field(default_factory=dict)


def handler_arguments(made_node: Function, spec: RouteSpec, typed: Mapping[str, str]) -> list[ast.arg]:
    kinds = {p.name: p for p in spec.route.params}
    given = fixed_parameters(made_node.args)
    for arg in given:
        assert arg.annotation is not None
        if arg.arg in typed:
            arg.annotation = parsed_at(typed[arg.arg], arg.annotation)
        p = kinds[arg.arg]
        if p.kind not in GIVEN and is_mutable(p.info.type):
            arg.annotation = handler_annotation(arg.annotation, p)
    return given


def handler_signature(made_node: Function, given: list[ast.arg], leading: list[ast.arg], index: int) -> None:
    made_node.args = ast.arguments([], leading, None, given, [None] * len(given), None, [])
    made_node.name = f"{HANDLER}{index}"
    made_node.returns = literal_node(None, made_node)
    made_node.decorator_list = []


def opened(node: Function, spec: RouteSpec, typed: Mapping[str, str]) -> tuple[Function, list[ast.arg], list[ast.stmt]]:
    made_node = copied(node)
    body = undocumented(made_node.body)
    return made_node, handler_arguments(made_node, spec, typed), body


def returned_at_once(body: list[ast.stmt]) -> list[ast.stmt]:
    made, last = body[-2:] if len(body) > 1 else (None, None)
    if not isinstance(made, ast.Assign) or not isinstance(made.value, ast.Call) or not isinstance(last, ast.Return):
        return body
    target = assigned_target(made)
    once = isinstance(target, ast.Name) and named(last.value, (target.id,)) and len(names_of(body, target.id)) == 2
    return [*body[:-2], placed(ast.Return(made.value), last)] if once else body


def handler_of(node: Function, spec: RouteSpec, index: int, handling: Handling) -> Function:
    made_node, given, body = opened(node, spec, handling.typed)
    request = placed(ast.arg(REQUEST, loaded("WebRequest", node)), node)
    own = next((a for a in given if a.arg == spec.route.request), None)
    if own is not None:
        request = own
        given = [a for a in given if a is not own]
    body = returned_at_once(body)
    if handling.live:
        shadowed = bound_names(made_node) | parameter_names(made_node) | set(functions_by_name(walk(made_node)))
        inlining = Inlining(handling.defs, shadowed)
        body = prepared(body, inlining)
        handling.inlined |= inlining.inlined
    placing = placement_of(body, handling.live)
    handling.streams = handling.streams or placing.streams()
    returns = RouteReturns(spec, index - 1, made_node.returns, handling.models)
    returns.placing = placing
    returns.request = request.arg
    body = replaced_in(body, returns)
    if falls_through(body):
        body += returns.empty(node)
    if returns.pour:
        body = poured_after(body, returns.pour, node)
    handler_signature(made_node, given, [request], index)
    made_node.body = body
    return asynced(made_node) if placing.streams() else made_node


def socket_handler_of(node: Function, spec: RouteSpec, index: int) -> Function:
    made_node, given, body = opened(node, spec, {})
    handler_signature(made_node, given, [], index)
    made_node.body = body or [placed(ast.Pass(), node)]
    return made_node
