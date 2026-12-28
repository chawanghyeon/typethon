import ast
import inspect

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.pydantic.fields import REPLACED, ComputedDecl, flag_setting, text_setting
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import keyword_items

OPTIONS = ("alias", "repr", "return_type", "title", "description")


def computed_options(call: ast.Call | None) -> dict[str, ast.expr]:
    if call is None:
        return {}
    given = keyword_items(call.keywords)
    if call.args or given is None:
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`computed_field` takes keywords only")
    for key, value in given.items():
        if key not in OPTIONS:
            message = f"`computed_field` takes {', '.join(OPTIONS)}; typethon has no `{key}`"
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, message)
    return given


def same_return_type(item: ast.FunctionDef, wanted: ast.expr) -> None:
    if item.returns is None or tree_text(item.returns) != tree_text(wanted):
        message = "`return_type` is the type the property returns, which its annotation already says"
        raise error_at(wanted, Code.INVALID_ARGUMENTS, message)


def computed_decl(item: ast.FunctionDef, call: ast.Call | None) -> ComputedDecl:
    given = computed_options(call)
    if "return_type" in given:
        same_return_type(item, given["return_type"])
    shown = flag_setting(given, "repr") if "repr" in given else True
    description = text_setting(given, "description")
    doc = ast.get_docstring(vars(item).get(REPLACED, item), clean=False)
    if description is None and doc:
        description = inspect.cleandoc(doc)
    return ComputedDecl(item.name, text_setting(given, "alias"), shown, text_setting(given, "title"), description)
