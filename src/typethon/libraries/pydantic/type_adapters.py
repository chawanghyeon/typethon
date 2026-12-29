import ast
from collections.abc import Callable
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.libraries.pydantic.source import DUMP_FLAGS, PYTHON_FLAG, dump_mode, statements
from typethon.middle.function_names import WRITTEN_AS
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.expressions import named
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded, recalled
from typethon.syntax.scopes import names_elsewhere
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import constant, declared_alias

HEAD = "TypeAdapter__"
DUMP_KEYS = ("by_alias", "exclude_none", "exclude_defaults", "exclude_unset")
OPTIONS = {"dump_json": ("indent", *DUMP_KEYS), "dump_python": ("mode", *DUMP_KEYS)}
METHODS = ("validate_python", "validate_json", "dump_python", "dump_json")
READ = (
    "try:\n        return ttw__native_model_loads(SOURCE, TYPE)\n"
    "    except ValueError as _caught:\n        raise ValidationError(str(_caught)) from None"
)
FLAG_PARAMS = (
    "by_alias: bool = False, exclude_none: bool = False, exclude_defaults: bool = False, exclude_unset: bool = False"
)


@dataclass
class Adapter:
    name: str
    annotation: ast.expr
    node: ast.stmt
    call: ast.Call
    used: dict[str, None] = field(default_factory=dict)

    @property
    def target(self) -> ast.Name:
        target = assigned_target(self.node) if isinstance(self.node, ast.Assign | ast.AnnAssign) else None
        assert isinstance(target, ast.Name)
        return target

    def function(self, method: str) -> str:
        return f"{HEAD}{self.name}_{method}"


def limited_names(tree: ast.Module) -> set[str]:
    found = {"Annotated"}
    for node in tree.body:
        alias, kept = declared_alias(node), constant(node)
        value = alias[1] if alias is not None else None if kept is None else kept[1].value
        name = alias[0] if alias is not None else "" if kept is None else kept[0]
        if value is not None and not isinstance(value, ast.Call) and found & read_names(value):
            found.add(name)
    return found


def declared(node: ast.stmt, name: str, call: ast.Call, limited: set[str]) -> Adapter:
    if sole_argument(call) is None:
        message = "`TypeAdapter` takes the type it reads, as `TypeAdapter(list[int])`, and no `config`"
        raise error_at(call, Code.INVALID_ARGUMENTS, message)
    annotation = call.args[0]
    if limited & read_names(annotation):
        message = "`TypeAdapter` reads a plain type; put the limits on the fields of a model"
        raise error_at(annotation, Code.UNSUPPORTED_SYNTAX, message)
    return Adapter(name, annotation, node, call)


def take_adapters(tree: ast.Module, errors: Diagnostics) -> dict[str, Adapter]:
    found: dict[str, Adapter] = {}
    limited = limited_names(tree)
    for node in tree.body:
        made = constant(node)
        if made is None:
            continue
        call = made[1].value
        if isinstance(call, ast.Call) and called_name(call) == "TypeAdapter":
            with errors.within():
                found[made[0]] = declared(node, made[0], call, limited)
    return found


class Calls(Transformer):
    def __init__(self, adapters: dict[str, Adapter], others: set[ast.Name], errors: Diagnostics) -> None:
        self.adapters = adapters
        self.others = others
        self.errors = errors

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if (
            not isinstance(func, ast.Attribute)
            or not isinstance(func.value, ast.Name)
            or func.value.id not in self.adapters
            or func.value in self.others
        ):
            self.generic_visit(node)
            return node
        adapter, func.value = self.adapters[func.value.id], placed(ast.Constant(None), func.value)
        self.generic_visit(node)
        with self.errors.within():
            return self.rewritten(node, adapter, func.attr)
        return node

    def rewritten(self, node: ast.Call, adapter: Adapter, method: str) -> ast.expr:
        if method not in METHODS:
            known = ", ".join(f"`{m}`" for m in METHODS)
            message = f"typethon gives a `TypeAdapter` {known}; `{method}` is not one of them"
            raise error_at(node.func, Code.UNSUPPORTED_SYNTAX, message)
        allowed = OPTIONS.get(method, ())
        stray = [kw for kw in node.keywords if kw.arg is None or kw.arg not in allowed]
        if sole_argument(node, False) is None or stray:
            takes = f"the value and {', '.join(allowed)}" if allowed else "the value alone"
            at: ast.AST = stray[0] if stray else node
            raise error_at(at, Code.INVALID_ARGUMENTS, f"`{method}` takes {takes}")
        adapter.used[method] = None
        self.errors.shown[adapter.function(method)] = f"{adapter.name}.{method}"
        return recalled(loaded(adapter.function(method), node), node)


def check_uses(tree: ast.Module, adapters: dict[str, Adapter], others: set[ast.Name], errors: Diagnostics) -> None:
    made = {id(kept[1].value) for node in tree.body if (kept := constant(node)) is not None}
    for node in walk(tree):
        if named(node, adapters) and isinstance(node.ctx, ast.Load) and node not in others:
            message = f"`{node.id}` is a `TypeAdapter`; only its methods can be called"
            with errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)
        if isinstance(node, ast.Call) and called_name(node) == "TypeAdapter" and id(node) not in made:
            message = "a `TypeAdapter` is made once, as a module-level `name = TypeAdapter(T)`"
            with errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)


def rewrite_calls(tree: ast.Module, adapters: dict[str, Adapter], errors: Diagnostics) -> None:
    others = names_elsewhere(tree, [a.target for a in adapters.values()])
    if adapters:
        Calls(adapters, others, errors).visit(tree)
    check_uses(tree, adapters, others, errors)


def validate_text(adapter: Adapter, method: str, parameter: str, source: str) -> str:
    head = f"def {adapter.function(method)}({parameter}) -> {tree_text(adapter.annotation)}:"
    body = READ.replace("SOURCE", source).replace("TYPE", tree_text(adapter.annotation))
    return f"{head}\n    {body}"


def dump_json_text(adapter: Adapter) -> str:
    params = f"value: {tree_text(adapter.annotation)}, *, {FLAG_PARAMS}, indent: int | None = None"
    head = f"def {adapter.function('dump_json')}({params}) -> bytes:"
    tail = (
        '    if indent is None:\n        return ttw__native_model_dumps(value, flags, -1).encode("utf-8")\n'
        '    return ttw__native_model_dumps(value, flags, indent).encode("utf-8")'
    )
    return f"{head}\n{DUMP_FLAGS}{tail}"


def dump_python_text(adapter: Adapter, json_only: bool) -> str:
    mode = dump_mode(json_only)
    params = f"value: {tree_text(adapter.annotation)}, *, {mode}, {FLAG_PARAMS}"
    head = f"def {adapter.function('dump_python')}({params}) -> JsonValue:"
    python = "" if json_only else PYTHON_FLAG
    return f"{head}\n{DUMP_FLAGS}{python}    return ttw__json_held(ttw__native_model_dumps(value, flags, -1))"


def adapter_text(adapter: Adapter, method: str, json_only: bool) -> str:
    if method == "validate_json":
        text = validate_text(adapter, method, "text: str", "text")
        name = adapter.function("validate_")
        return f"{text}\n\n{text.replace(f'{name}json(text: str)', f'ttw__{name}bytes(text: bytes)')}"
    if method == "validate_python":
        return validate_text(adapter, method, "value: JsonValue", "value")
    if method == "dump_json":
        return dump_json_text(adapter)
    return dump_python_text(adapter, json_only)


def written_method(function: ast.stmt) -> str:
    assert isinstance(function, ast.FunctionDef)
    return next((m for m in METHODS if function.name.endswith(m)), "validate_json")


def replace_adapters(tree: ast.Module, adapters: dict[str, Adapter], diverges: Callable[[ast.expr], bool]) -> None:
    for adapter in adapters.values():
        texts = [adapter_text(adapter, m, diverges(adapter.annotation)) for m in adapter.used]
        made = statements(texts, adapter.node)
        for function in made:
            vars(function)[WRITTEN_AS] = written_method(function)
        index = tree.body.index(adapter.node)
        tree.body[index : index + 1] = made
