import ast
from collections.abc import Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    help_only,
    inserted,
    replaced,
)
from typethon.libraries.pydantic.fields import ModelDecl, raw_validators
from typethon.syntax.annotation_parts import named_base, subscripted_name, subscripts
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.calls import called_on
from typethon.syntax.expressions import string_literal
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import Transformer, walk

RAW = "$model_raw"
SCHEMA_MARK = "\x04schema\x04"
SCHEMA_MODES = ("validation", "serialization")
KEY_CALLS = ("list", "sorted", "set", "tuple", "len")
FIELDS_ADVICE = (
    "`model_fields` holds `FieldInfo` objects, which typethon lacks; its keys are `list(Model.model_fields)`"
)


def class_of(e: ast.expr, decls: Mapping[str, ModelDecl]) -> ModelDecl | None:
    return decls.get(named_base(e) or "")


def instance_name(e: ast.expr) -> str:
    head = subscripted_name(e)
    if head is not None and isinstance(e, ast.Subscript):
        return f"{head.id}[{', '.join(tree_text(p) for p in subscripts(e))}]"
    return e.id if isinstance(e, ast.Name) else ""


def raw_construct(node: ast.Call, decls: Mapping[str, ModelDecl]) -> ast.Call | None:
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr == "model_construct"):
        return None
    decl = class_of(func.value, decls)
    if decl is None:
        return None
    if any(kw.arg is None for kw in node.keywords):
        message = "`model_construct` takes the fields as keywords; `**` would store a `dict[str, Any]` unchecked"
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only("name each field"))
    if decl.root or decl.kind is not None:
        message = "`model_construct` of a `RootModel` or a settings class is not supported"
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only("call the class"))
    if any(raw_validators(decl, f.name) for f in decl.fields):
        message = (
            f"`model_construct` keeps the fields of `{decl.name}` unread, and a `before` validator that takes `Any` "
            "is what reads one"
        )
        fix = Fix("call the class, which runs it", Applicability.UNSAFE, (replaced(func, tree_text(func.value)),))
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, fix)
    marked = placed(ast.keyword(RAW, placed(ast.Constant(True), node)), node)
    return placed(ast.Call(func.value, node.args, [*node.keywords, marked]), node)


def schema_options(node: ast.Call) -> str:
    mode = "validation"
    for kw in node.keywords:
        text = string_literal(kw.value)
        if kw.arg != "mode" or text not in SCHEMA_MODES:
            message = '`model_json_schema` takes `mode="validation"` or `mode="serialization"`, as a literal'
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, message)
        mode = text
    if node.args:
        raise error_at(node.args[0], Code.INVALID_ARGUMENTS, "`model_json_schema` takes keywords only")
    return mode


def schema_call(node: ast.Call, decls: Mapping[str, ModelDecl]) -> ast.Call | None:
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr == "model_json_schema"):
        return None
    if class_of(func.value, decls) is None:
        return None
    text = f"{SCHEMA_MARK}{instance_name(func.value)}\x04{schema_options(node)}"
    return called("$json_held", [placed(ast.Constant(text), node)], node)


def key_contexts(tree: ast.AST) -> set[int]:
    allowed: set[int] = set()
    for node in walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in KEY_CALLS:
            allowed.update(id(a) for a in node.args[:1])
        elif (held := called_on(node, "keys")) is not None:
            allowed.add(id(held))
        elif isinstance(node, ast.For | ast.comprehension):
            allowed.add(id(node.iter))
        elif isinstance(node, ast.Compare) and all(isinstance(op, ast.In | ast.NotIn) for op in node.ops):
            allowed.update(id(c) for c in node.comparators)
    return allowed


class FieldKeys(Transformer):
    def __init__(self, tree: ast.AST, decls: Mapping[str, ModelDecl], errors: Diagnostics) -> None:
        self.decls = decls
        self.errors = errors
        self.allowed = key_contexts(tree)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        decl = class_of(node.value, self.decls) if node.attr == "model_fields" else None
        if decl is None:
            return node
        if id(node) not in self.allowed:
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, FIELDS_ADVICE)
            return node
        keys = [placed(ast.Constant(f.name), node) for f in decl.fields]
        return placed(ast.Dict([*keys], [placed(ast.Constant(True), node) for _ in keys]), node)


def positional_fix(node: ast.Call, decl: ModelDecl) -> Fix | None:
    if len(node.args) > len(decl.fields):
        return None
    edits = tuple(inserted(a.lineno, f"{f.name}=", a.col_offset) for a, f in zip(node.args, decl.fields, strict=False))
    return Fix("name each argument; pydantic takes keywords only", Applicability.UNSAFE, edits)


def positional(node: ast.Call, decl: ModelDecl) -> CompileError:
    message = f"`{decl.name}` takes keyword arguments only, as pydantic's models do"
    return error_at(node.args[0], Code.INVALID_ARGUMENTS, message, positional_fix(node, decl))


def named_positionals(node: ast.Call, decl: ModelDecl) -> None:
    if len(node.args) > len(decl.fields):
        message = f"`{decl.name}` takes at most {len(decl.fields)} positional arguments, got {len(node.args)}"
        raise error_at(node.args[len(decl.fields)], Code.INVALID_ARGUMENTS, message)
    given = [placed(ast.keyword(f.name, a), a) for f, a in zip(decl.fields, node.args, strict=False)]
    node.keywords[:0] = given
    node.args = []
