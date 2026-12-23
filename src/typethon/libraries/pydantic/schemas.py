import ast
import json

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.libraries.json.crossing import crossing
from typethon.libraries.pydantic.calls import SCHEMA_MARK
from typethon.libraries.pydantic.json_schema import (
    REF_PREFIX,
    SchemaBook,
    component_name,
    definitions_of,
    mapping,
    sorted_like_pydantic,
)
from typethon.middle.program import Program
from typethon.syntax.walk import walk

DEFINITIONS = "#/$defs/"


def retargeted(value: object) -> object:
    if isinstance(value, dict):
        return {key: retargeted(item) for key, item in value.items()}
    if isinstance(value, list):
        return [retargeted(item) for item in value]
    if isinstance(value, str) and value.startswith(REF_PREFIX):
        return DEFINITIONS + value.removeprefix(REF_PREFIX)
    return value


def schema_document(prog: Program, name: str, mode: str) -> str:
    book = SchemaBook(definitions_of(prog), pydantic=True)
    top = book.model_def(name, mode)
    shared = (name, mode) in book.defs
    document, definitions = book.finish({"$ref": DEFINITIONS + component_name(name)} if shared else top)
    found = mapping(retargeted(document))
    if definitions:
        found["$defs"] = retargeted(definitions)
    return json.dumps(sorted_like_pydantic(found), ensure_ascii=False)


def schema_nodes(prog: Program) -> list[ast.Constant]:
    return [
        n
        for func in prog.funcs.values()
        for n in walk(func.node)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith(SCHEMA_MARK)
    ]


def fill_schemas(prog: Program, errors: Diagnostics) -> None:
    texts: dict[str, str] = {}
    for node in schema_nodes(prog):
        mark = str(node.value)
        with errors.within():
            name, _, mode = mark.removeprefix(SCHEMA_MARK).partition("\x04")
            if name not in crossing(prog).models:
                raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` is not a model of this program")
            if mark not in texts:
                texts[mark] = schema_document(prog, name, mode)
            node.value = texts[mark]
