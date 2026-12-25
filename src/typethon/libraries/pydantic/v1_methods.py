import ast
from collections.abc import Mapping

from typethon.diagnostics.errors import Note, span_of
from typethon.libraries.pydantic.fields import ModelDecl
from typethon.libraries.pydantic.source import DUMP_JSON, DUMP_MODEL, PYTHON_FLAG, parsed
from typethon.middle.program import completes

DICT = DUMP_MODEL.replace("def model_dump(", "def dict(").replace("    MODE,\n", "")
DICT = DICT.replace("PYTHON", PYTHON_FLAG.partition("\n")[2].replace("        ", "    "))
JSON = DUMP_JSON.replace("def model_dump_json(", "def json(").replace("    indent: int | None = None,\n", "")
JSON = JSON.partition("    if indent is None:")[0] + "    return ttw__native_model_dumps(self, flags, -1)"
COPY = "def copy(self, *, deep: bool = False) -> Self:\n    return ttw__native_copy(self)"
PARSE_RAW = """@staticmethod
def parse_raw(b: str) -> Self:
    try:
        _value = ttw__json_loads(b)
    except ValueError as _caught:
        _model_failed(TITLE, [_model_custom("__root__", str(_caught), "value_error.jsondecode", repr(b), "str"CONTEXT)])
        raise
    try:
        return ttw__native_model_loads(_value, Self)
    except ValueError as _caught:
        raise ValidationError(str(_caught))"""


def v1_texts(decl: ModelDecl) -> dict[str, str]:
    raw = PARSE_RAW.replace("TITLE", repr(decl.name)).replace("CONTEXT", ', ""' if decl.detailed else "")
    return {"dict": DICT, "json": JSON, "copy": COPY, "parse_raw": raw}


def extends(decl: ModelDecl, name: str, decls: Mapping[str, ModelDecl]) -> bool:
    base = decls.get(decl.base or "")
    return base is not None and (base.name == name or extends(base, name, decls))


def v1_methods(decl: ModelDecl, used: set[str], decls: Mapping[str, ModelDecl]) -> list[ast.stmt]:
    made: list[ast.stmt] = []
    held = {f.name for child in decls.values() if extends(child, decl.name, decls) for f in child.fields}
    for name, text in v1_texts(decl).items():
        if name in used and name not in decl.methods and name not in held:
            method = parsed(text, decl.node, ast.FunctionDef)
            note = f"`{decl.name}` takes `{name}` from `BaseModel`"
            completes(method, Note(span_of(decl.node), note, inherited=True))
            made.append(method)
    return made
