import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.pydantic.fields import Config, ModelDecl
from typethon.syntax.astutil import placed, relocated

EXTRA_FIELD = "model_extra"
EXTRA_TYPE = "dict[str, JsonValue]"
EXTRA_ATTRIBUTE = "__pydantic_extra__"


def allows(decl: ModelDecl) -> bool:
    return decl.config.extra == "allow"


def check_extra(parent: Config | None, config: Config, root: bool, at: ast.AST) -> None:
    if config.extra == "allow" and root:
        raise error_at(
            at, Code.INVALID_CLASS_DEFINITION, '`extra="allow"` needs a model with fields, not a `RootModel`'
        )
    if parent is not None and (parent.extra == "allow") != (config.extra == "allow"):
        message = (
            '`extra="allow"` is the same in a subclass as in its base model, whose objects the subclass stands in for'
        )
        raise error_at(at, Code.INVALID_CLASS_DEFINITION, message)


def extra_declaration(at: ast.AST) -> ast.stmt:
    [made] = ast.parse(f"{EXTRA_FIELD}: {EXTRA_TYPE}").body
    return relocated(made, at)


def extra_parameter() -> str:
    return f"{EXTRA_FIELD}: own[{EXTRA_TYPE}]"


def extra_store() -> str:
    return f"self.{EXTRA_FIELD} = {EXTRA_FIELD}"


def extra_entry(key: str) -> str:
    return f"self.{EXTRA_FIELD}[{key}]"


def known_key(decl: ModelDecl, key: str | None) -> bool:
    return any(f.takes_key(key, decl.config.populate_by_name) for f in decl.fields)


def split_extras(node: ast.Call, decl: ModelDecl) -> None:
    if not allows(decl):
        return
    extras = [kw for kw in node.keywords if kw.arg is not None and not known_key(decl, kw.arg)]
    node.keywords = [kw for kw in node.keywords if kw not in extras]
    keys: list[ast.expr | None] = [placed(ast.Constant(kw.arg), kw.value) for kw in extras]
    display = placed(ast.Dict(keys, [kw.value for kw in extras]), node)
    node.keywords.append(placed(ast.keyword(EXTRA_FIELD, display), node))
