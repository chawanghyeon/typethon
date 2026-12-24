import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.libraries.fastapi.params import Unit, unit_of
from typethon.middle.natives import built
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_within
from typethon.syntax.expressions import string_literal
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import walk

ORIGIN = "cors_origin"
OPTION = "allow_origin_regex"
SOURCE = f"def ttw__{ORIGIN}{{}}(origin: str) -> bool:\n    return re.fullmatch(None, origin) is not None\n"


def origin_name(index: int) -> str:
    return f"${ORIGIN}{index}"


def regex_keyword(call: ast.Call, unit: Unit) -> ast.keyword | None:
    first = call.args[0] if call.args else None
    if first is None or unit.imports.web_name(first) != "CORSMiddleware":
        return None
    return next((k for k in call.keywords if k.arg == OPTION), None)


def origin_function(index: int, pattern: ast.expr) -> ast.stmt:
    [func] = built(SOURCE.format(index), pattern)
    for node in walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "fullmatch":
            node.args[0] = pattern
    return func


def lower_origins(tree: ast.Module, errors: Diagnostics) -> None:
    unit = unit_of(tree)
    calls = calls_within(tree)
    keys = [key for call in calls if (key := regex_keyword(call, unit)) is not None]
    functions: list[ast.stmt] = []
    for key in keys:
        with errors.within(key.value):
            if string_literal(key.value) is None:
                raise error_at(
                    key.value,
                    Code.INVALID_ARGUMENT_TYPE,
                    "`allow_origin_regex` is a text written out, as the pattern is compiled before the program runs",
                )
            index = len(functions)
            functions.append(origin_function(index, key.value))
            key.value = placed(ast.Name(origin_name(index), ast.Load()), key.value)
    if functions:
        at = after_imports(tree.body)
        tree.body[at:at] = [placed(ast.Import([ast.alias("re")]), functions[0])]
        tree.body += functions
