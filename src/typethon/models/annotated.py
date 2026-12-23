import ast
import copy
from collections.abc import Mapping
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.models.fields import (
    Config,
    FieldDecl,
    SerializerDecl,
    Validator,
    core_of,
    kind_of,
    located,
    parsed_expression,
)
from typethon.models.source import parsed
from typethon.syntax.astutil import named, sole_argument, string_literal, tree_text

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


def hook_name(call: ast.Call) -> str:
    return call.func.id if isinstance(call.func, ast.Name) else ""


def lambda_target(first: ast.Lambda, call: ast.Call) -> Target:
    a = first.args
    if len(a.args) != 1 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults or a.posonlyargs:
        message = f"the lambda of `{hook_name(call)}` takes the value and nothing else"
        raise error_at(first, Code.INVALID_ARGUMENTS, message)
    return Target(a.args[0].arg, copy.deepcopy(first.body), None)


def function_target(first: ast.Name, found: ast.FunctionDef) -> Target:
    return Target(VALUE, parsed_expression(f"{found.name}({VALUE})", first), found.returns)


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
        return function_target(first, functions[first.id])
    built = None if first is None else builtin_target(first, hook_name(call) == "PlainSerializer")
    if built is None:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{hook_name(call)}` takes {SHAPES[hook_name(call)]}")
    return built


def forwarding(f: FieldDecl, head: str, body: ast.expr, hooks: Hooks) -> ast.FunctionDef:
    node = parsed(f"{head}\n    pass", f.node, ast.FunctionDef)
    node.body = [located(ast.Return(body), f.node)]
    hooks.methods.append(node)
    return node


def classmethod_of(f: FieldDecl, node: ast.FunctionDef) -> None:
    node.decorator_list = [located(ast.Name("classmethod", ast.Load()), f.node)]


def validator_hook(f: FieldDecl, call: ast.Call, target: Target, index: int, hooks: Hooks) -> None:
    mode = "before" if hook_name(call) == "BeforeValidator" else "after"
    if call.keywords:
        raise error_at(call.keywords[0].value, Code.UNSUPPORTED_SYNTAX, f"`{hook_name(call)}` takes the function alone")
    shown = tree_text(f.annotation)
    head = f"def model_hook_{mode}_{f.name}_{index}(cls, {target.param}: {shown}) -> {shown}:"
    node = forwarding(f, head, target.body, hooks)
    classmethod_of(f, node)
    hooks.validators.append(Validator(node.name, (f.name,), mode, node))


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
    node = forwarding(
        f, f"def model_hook_write_{f.name}_{index}({params}) -> {tree_text(returns)}:", target.body, hooks
    )
    hooks.serializers.append(SerializerDecl(node.name, f.name, json_only, node))


def case_hook(f: FieldDecl, change: str, hooks: Hooks) -> None:
    shown = tree_text(f.annotation)
    head = f"def model_hook_case_{f.name}(cls, {VALUE}: {shown}) -> {shown}:"
    node = forwarding(f, head, parsed_expression(f"{VALUE}.{change}()", f.node), hooks)
    if core_of(f.annotation)[1]:
        node.body.insert(0, parsed(f"if {VALUE} is None:\n    return None", f.node, ast.If))
    classmethod_of(f, node)
    hooks.validators.append(Validator(node.name, (f.name,), "after", node))


def text_settings(f: FieldDecl, config: Config, hooks: Hooks) -> None:
    lower, upper = config.str_to_lower, config.str_to_upper
    least, most = config.str_min_length, config.str_max_length
    if not (lower or upper or least is not None or most is not None):
        return
    if kind_of(core_of(f.annotation)[0]) != "str":
        if any(isinstance(n, ast.Name) and n.id == "str" for n in ast.walk(f.annotation)):
            where = f"`{f.name}` holds `str` inside another type, where pydantic applies the text settings too"
            raise error_at(f.node, Code.UNSUPPORTED_SYNTAX, where)
        return
    if lower and upper:
        raise error_at(f.node, Code.INVALID_CLASS_DEFINITION, "`str_to_lower` and `str_to_upper` change the same text")
    if lower or upper:
        case_hook(f, "lower" if lower else "upper", hooks)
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
            target = target_of(call, functions)
            if hook_name(call) == "PlainSerializer":
                serializer_hook(f, call, target, index, hooks)
            else:
                validator_hook(f, call, target, index, hooks)
    return hooks
