import ast
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.pydantic.fields import (
    UNCHANGING,
    Config,
    FieldDecl,
    Later,
    SerializerDecl,
    Validator,
    core_of,
    kind_of,
    parsed_expression,
)
from typethon.libraries.pydantic.json_schema import library_value
from typethon.libraries.pydantic.raw import HOOK, JSON, OUTPUT, takes_any, tests_kind
from typethon.libraries.pydantic.source import parsed
from typethon.middle.natives import COPIED
from typethon.syntax.annotation_parts import immutable
from typethon.syntax.astutil import relocated, tree_text
from typethon.syntax.calls import sole_argument
from typethon.syntax.compile_time import STRING_METHODS, evaluated, single_return, unknown_part
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import Transformer, copied, walk

WHEN_USED = ("always", "json")
CHECKS = "the name of a function of the program that takes the value and returns it, a lambda or a method of `str`"
SHAPES = {
    "AfterValidator": CHECKS,
    "BeforeValidator": CHECKS,
    "PlainSerializer": "the name of a function of the program that takes the value and returns what is written, "
    "a lambda, or `str`, `int`, `float`, `bool`, `repr` or `len`",
}
STR_METHODS = ("strip", "lstrip", "rstrip", "lower", "upper", "title", "capitalize", "swapcase", "casefold")
WRITTEN = {"str": "str", "repr": "str", "int": "int", "float": "float", "bool": "bool", "len": "int"}
TEXT_SETTINGS = ("str_to_lower", "str_to_upper", "str_min_length", "str_max_length")
VALUE = "value"
LIBRARY_METHODS = (
    "isoformat",
    "strftime",
    "total_seconds",
    "days",
    "seconds",
    "year",
    "month",
    "day",
    "hour",
    "minute",
    "second",
    "hex",
)
BUILTINS = {made.__name__: made for made in (str, repr, int, float, bool, len, round, abs, min, max, sorted, list)}


@dataclass
class Hooks:
    validators: list[Validator] = field(default_factory=list)
    serializers: list[SerializerDecl] = field(default_factory=list)
    methods: list[ast.FunctionDef] = field(default_factory=list)


@dataclass
class Target:
    param: str
    body: ast.expr
    returns: ast.expr | None
    called: ast.FunctionDef | None = None
    raw: bool = False


class KeptReturns(Transformer):
    def __init__(self, param: str, raw: bool = False) -> None:
        self.param = param
        self.raw = raw

    def owned(self, e: ast.expr | None) -> ast.expr | None:
        if isinstance(e, ast.IfExp):
            e.body, e.orelse = self.owned(e.body) or e.body, self.owned(e.orelse) or e.orelse
        elif isinstance(e, ast.BoolOp):
            e.values = [self.owned(value) or value for value in e.values]
        elif self.raw and isinstance(e, ast.Call) and not named(e.func, (COPIED, OUTPUT)):
            return called(OUTPUT, [e], e)
        return called(COPIED, [e], e) if named(e, (self.param,)) else e

    def visit_Return(self, node: ast.Return) -> ast.Return:
        node.value = self.owned(node.value)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        return node


def keep_value(item: ast.FunctionDef, annotation: ast.expr | None, raw: bool = False) -> None:
    if annotation is not None and not immutable(annotation, UNCHANGING):
        returns = KeptReturns(item.args.args[1].arg, raw)
        item.body = replaced_in(item.body, returns)


def hook_name(call: ast.Call) -> str:
    return call.func.id if isinstance(call.func, ast.Name) else ""


def lambda_target(first: ast.Lambda, call: ast.Call) -> Target:
    a = first.args
    if len(a.args) != 1 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults or a.posonlyargs:
        message = f"the lambda of `{hook_name(call)}` takes the value and nothing else"
        raise error_at(first, Code.INVALID_ARGUMENTS, message)
    return Target(a.args[0].arg, copied(first.body), None, raw=tests_kind(first))


def function_target(first: ast.Name, found: ast.FunctionDef, call: ast.Call) -> Target:
    params = found.args.args
    raw = named(call.func, ("BeforeValidator",)) and bool(params) and takes_any(params[0].annotation)
    return Target(VALUE, parsed_expression(f"{found.name}({VALUE})", first), found.returns, found, raw)


def builtin_target(first: ast.expr, serializer: bool) -> Target | None:
    if isinstance(first, ast.Attribute) and named(first.value, ("str",)) and first.attr in STR_METHODS:
        return Target(VALUE, parsed_expression(f"{VALUE}.{first.attr}()", first), ast.Name("str", ast.Load()))
    if serializer and isinstance(first, ast.Name) and first.id in WRITTEN:
        return Target(VALUE, parsed_expression(f"{first.id}({VALUE})", first), ast.Name(WRITTEN[first.id], ast.Load()))
    if isinstance(first, ast.Name) and first.id == "abs":
        return Target(VALUE, parsed_expression(f"abs({VALUE})", first), None)
    return None


def target_of(call: ast.Call, functions: Mapping[str, ast.FunctionDef]) -> Target:
    first = sole_argument(call, alone=False)
    if isinstance(first, ast.Lambda):
        return lambda_target(first, call)
    if named(first, functions):
        return function_target(first, functions[first.id], call)
    built = None if first is None else builtin_target(first, hook_name(call) == "PlainSerializer")
    if built is None:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{hook_name(call)}` takes {SHAPES[hook_name(call)]}")
    return built


def written_default(f: FieldDecl, target: Target) -> tuple[object, ...] | None:
    default = f.default if f.written is None else f.written
    result = (target.param, target.body) if target.called is None else single_return(target.called)
    if default is None or result is None:
        return None
    param, e = result
    if unknown_part(e, {param, *BUILTINS}, (*STR_METHODS, *STRING_METHODS, *LIBRARY_METHODS)) is not None:
        return None
    try:
        given = library_value(default)
    except (ArithmeticError, ValueError, TypeError, SyntaxError, RecursionError):
        return None
    try:
        return (evaluated(e, BUILTINS, {param: given}),)
    except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError):
        return ()


def forwarding(f: FieldDecl, head: str, body: ast.expr, hooks: Hooks) -> ast.FunctionDef:
    raw = named(f.annotation, (JSON,))
    node = parsed(f"{head}\n    pass", f.node, ast.FunctionDef)
    if isinstance(body, ast.Call) and isinstance(body.func, ast.Name) and not immutable(f.annotation, UNCHANGING):
        body.args = [called(COPIED, [a], a) for a in body.args]
        body = called(OUTPUT if raw else COPIED, [body], body)
    node.body = [relocated(ast.Return(body), f.node)]
    keep_value(node, f.annotation, raw)
    hooks.methods.append(node)
    return node


def classmethod_of(f: FieldDecl, node: ast.FunctionDef) -> None:
    node.decorator_list = [relocated(ast.Name("classmethod", ast.Load()), f.node)]


def validator_hook(f: FieldDecl, call: ast.Call, target: Target, index: int, hooks: Hooks) -> None:
    mode = "before" if hook_name(call) == "BeforeValidator" else "after"
    if call.keywords:
        raise error_at(call.keywords[0].value, Code.UNSUPPORTED_SYNTAX, f"`{hook_name(call)}` takes the function alone")
    raw = mode == "before" and target.raw
    held = replace(f, annotation=loaded(JSON, f.node)) if raw else f
    shown = tree_text(held.annotation)
    head = f"def {HOOK}{mode}_{f.name}_{index}(cls, {target.param}: {shown}) -> {shown}:"
    node = forwarding(held, head, target.body, hooks)
    classmethod_of(f, node)
    hooks.validators.append(Validator(node.name, (f.name,), mode, node, raw=raw))


def serializer_options(call: ast.Call) -> tuple[ast.expr | None, bool]:
    written: ast.expr | None = None
    json_only = False
    for kw in call.keywords:
        text = string_literal(kw.value)
        if kw.arg == "return_type":
            written = kw.value
        elif kw.arg == "when_used" and text in WHEN_USED:
            json_only = text == "json"
        else:
            message = '`PlainSerializer` takes the function, `return_type` and `when_used` (`"always"` or `"json"`)'
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, message)
    return written, json_only


def serializer_hook(f: FieldDecl, call: ast.Call, target: Target, index: int, hooks: Hooks) -> None:
    written, json_only = serializer_options(call)
    returns = written if written is not None else target.returns
    if returns is None:
        message = "a lambda in `PlainSerializer` needs `return_type=`, the type written in the OpenAPI schema"
        raise error_at(call, Code.INVALID_RETURN_TYPE, message)
    params = f"self, {target.param}: {tree_text(f.annotation)}"
    node = forwarding(f, f"def {HOOK}write_{f.name}_{index}({params}) -> {tree_text(returns)}:", target.body, hooks)
    hooks.serializers.append(SerializerDecl(node.name, f.name, json_only, node, True, written_default(f, target)))


def text_hook(f: FieldDecl, name: str, change: str, hooks: Hooks) -> None:
    shown = tree_text(f.annotation)
    head = f"def {name}(cls, {VALUE}: {shown}) -> {shown}:"
    node = forwarding(f, head, parsed_expression(f"{VALUE}.{change}()", f.node), hooks)
    if core_of(f.annotation)[1]:
        node.body.insert(0, parsed(f"if {VALUE} is None:\n    return None", f.node, ast.If))
    classmethod_of(f, node)
    hooks.validators.append(Validator(node.name, (f.name,), "after", node))


def reject_other_case(f: FieldDecl, later: Later, hooks: Hooks) -> None:
    if kind_of(core_of(f.annotation)[0]) != "str":
        message = f"`StringConstraints` changes a `str` field, and `{f.name}` is `{tree_text(f.annotation)}`"
        raise error_at(later.node, Code.INVALID_ARGUMENT_TYPE, message)
    if later.change != "strip" and any(v.name == f"{HOOK}case_{f.name}" for v in hooks.validators):
        message = "`model_config` and `StringConstraints` both change the letters of this field: keep one of them"
        raise error_at(later.node, Code.INVALID_CLASS_DEFINITION, message)


def later_hook(f: FieldDecl, later: Later, index: int, hooks: Hooks) -> None:
    name = f"{HOOK}later_{f.name}_{index}"
    if later.change is not None:
        reject_other_case(f, later, hooks)
        text_hook(f, name, later.change, hooks)
    elif later.limits or later.pattern is not None:
        node = parsed(f"def {name}(cls) -> None:\n    pass", f.node, ast.FunctionDef)
        hooks.validators.append(Validator(name, (f.name,), "after", node, later=later))


def text_settings(f: FieldDecl, config: Config, hooks: Hooks) -> None:
    lower, upper = config.str_to_lower, config.str_to_upper
    least, most = config.str_min_length, config.str_max_length
    if not (lower or upper or least is not None or most is not None):
        return
    if kind_of(core_of(f.annotation)[0]) != "str":
        if any(isinstance(n, ast.Name) and n.id == "str" for n in walk(f.annotation)):
            where = f"`{f.name}` holds `str` inside another type, where pydantic applies the text settings too"
            raise error_at(f.node, Code.UNSUPPORTED_SYNTAX, where)
        return
    if lower and upper:
        raise error_at(f.node, Code.INVALID_CLASS_DEFINITION, "`str_to_lower` and `str_to_upper` change the same text")
    if lower or upper:
        text_hook(f, f"{HOOK}case_{f.name}", "lower" if lower else "upper", hooks)
    f.config_limits = {k: v for k, v in (("min_length", least), ("max_length", most)) if v is not None}


def changed_text_settings(parent: Config, config: Config, at: ast.AST) -> None:
    for key in TEXT_SETTINGS:
        if getattr(parent, key) != getattr(config, key):
            message = f"a subclass keeps the `{key}` of its base model, which its inherited fields were built with"
            raise error_at(at, Code.INVALID_CLASS_DEFINITION, message)


def annotated_hooks(fields: list[FieldDecl], functions: Mapping[str, ast.FunctionDef], config: Config) -> Hooks:
    hooks = Hooks()
    for f in fields:
        text_settings(f, config, hooks)
        for index, call in enumerate(f.hooks):
            if isinstance(call, Later):
                later_hook(f, call, index, hooks)
                continue
            target = target_of(call, functions)
            if hook_name(call) == "PlainSerializer":
                serializer_hook(f, call, target, index, hooks)
            else:
                validator_hook(f, call, target, index, hooks)
    return hooks
