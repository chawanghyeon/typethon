import ast
from collections.abc import Mapping
from dataclasses import dataclass, field

from typethon.astutil import sole_argument, string_literal, tree_text
from typethon.codes import Code
from typethon.errors import error_at
from typethon.model_fields import FieldDecl, SerializerDecl, Validator, located
from typethon.model_source import parsed

WHEN_USED = ("always", "json")
CHECKS = "the name of a function of the program that takes the value and returns it"
SHAPES = {
    "AfterValidator": CHECKS,
    "BeforeValidator": CHECKS,
    "PlainSerializer": "the name of a function of the program that takes the value and returns what is written",
}


@dataclass
class Hooks:
    validators: list[Validator] = field(default_factory=list)
    serializers: list[SerializerDecl] = field(default_factory=list)
    methods: list[ast.FunctionDef] = field(default_factory=list)


def hook_name(call: ast.Call) -> str:
    return call.func.id if isinstance(call.func, ast.Name) else ""


def function_named(call: ast.Call, functions: Mapping[str, ast.FunctionDef]) -> ast.FunctionDef:
    name = hook_name(call)
    first = sole_argument(call, alone=False)
    found = functions.get(first.id) if isinstance(first, ast.Name) else None
    if found is None:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes {SHAPES[name]}")
    return found


def forwarding(f: FieldDecl, head: str, found: ast.FunctionDef, hooks: Hooks) -> ast.FunctionDef:
    node = parsed(f"{head}\n    return {found.name}(value)", f.node, ast.FunctionDef)
    hooks.methods.append(node)
    return node


def validator_hook(f: FieldDecl, call: ast.Call, found: ast.FunctionDef, index: int, hooks: Hooks) -> None:
    mode = "before" if hook_name(call) == "BeforeValidator" else "after"
    if call.keywords:
        raise error_at(call.keywords[0].value, Code.UNSUPPORTED_SYNTAX, f"`{hook_name(call)}` takes the function alone")
    shown = tree_text(f.annotation)
    head = f"def model_hook_{mode}_{f.name}_{index}(cls, value: {shown}) -> {shown}:"
    node = forwarding(f, head, found, hooks)
    node.decorator_list = [located(ast.Name("classmethod", ast.Load()), f.node)]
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


def serializer_hook(f: FieldDecl, call: ast.Call, found: ast.FunctionDef, index: int, hooks: Hooks) -> None:
    written, json_only = serializer_options(call)
    returns = written if written is not None else found.returns
    if returns is None:
        message = f"`{found.name}` writes no return type, which is the type of the value in the OpenAPI schema"
        raise error_at(call, Code.INVALID_RETURN_TYPE, message)
    head = f"def model_hook_write_{f.name}_{index}(self, value: {tree_text(f.annotation)}) -> {tree_text(returns)}:"
    node = forwarding(f, head, found, hooks)
    hooks.serializers.append(SerializerDecl(node.name, f.name, json_only, node))


def annotated_hooks(fields: list[FieldDecl], functions: Mapping[str, ast.FunctionDef]) -> Hooks:
    hooks = Hooks()
    for f in fields:
        for index, call in enumerate(f.hooks):
            found = function_named(call, functions)
            if hook_name(call) == "PlainSerializer":
                serializer_hook(f, call, found, index, hooks)
            else:
                validator_hook(f, call, found, index, hooks)
    return hooks
