import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import (
    QUALIFIER,
    CText,
    Derived,
    DerivedCall,
    Expansion,
    Forms,
    Header,
    Library,
    Phase,
    Picked,
    Site,
    Stage,
    Variant,
    defined_in,
    internal_name,
)
from typethon.middle.natives import native_table
from typethon.middle.types import BYTES, INT, NONE, STR, ClassRules, ClassT, Mode, PythonTwin, Type
from typethon.syntax.import_forms import defined_names
from typethon.syntax.imports import loads_from
from typethon.syntax.new_nodes import name_import
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import walk

MODULE = "bytearray"
NAME = internal_name(MODULE, MODULE)
BUFFER = "objects/bytearray.h"
TWIN = PythonTwin("builtins", MODULE, header="objects/bytearray_python.h", changes=True)
CHANGES: dict[str, tuple[Type, ...]] = {
    "bytearray_store": (INT, INT),
    "bytearray_push": (INT,),
    "bytearray_splice": (INT, INT, BYTES),
    "bytearray_reverse": (),
}
BUILTIN = "`bytearray` is a builtin, not a module"


def check_change(name: str, site: Site, e: ast.Call) -> Type:
    site.args(e, [(BYTES, Mode.INOUT), *((t, Mode.READ) for t in CHANGES[name])], name)
    site.derive(e, name)
    return NONE


def change(name: str, call: DerivedCall) -> CText:
    return CText(f"tt_{name}({', '.join(call.args)}, {call.line})", (), (BUFFER,))


def changing(name: str) -> Derived:
    return Derived(lambda call: change(name, call), lambda site, e, expected: check_change(name, site, e))


def taking(method: str, parameter: str, *kinds: Type) -> Variant:
    return Variant(method, 0, parameter, Picked.TYPE, kinds)


COMPARED = {"__eq__": "equals", "__lt__": "less", "__le__": "most", "__gt__": "more", "__ge__": "least"}
BUFFERS = (BYTES, ClassT(NAME))
KINDS = {"bytes": BUFFERS, "size": (INT,), "text": (STR,)}
MADE = internal_name(MODULE, f"{MODULE}{QUALIFIER}of")
VARIANTS = {
    **{f"{NAME}.{name}": (taking(f"{NAME}.${other}_bytes", "other", BYTES),) for name, other in COMPARED.items()},
    MADE: tuple(taking(f"{MADE}_{kind}", "source", *types) for kind, types in KINDS.items()),
    f"{NAME}.extend": (taking(f"{NAME}.$extend_bytes", "items", *BUFFERS),),
    f"{NAME}.__contains__": (taking(f"{NAME}.$contains_bytes", "value", *BUFFERS),),
    f"{NAME}.$setitem__": (taking(f"{NAME}.$set_slice", "value", *BUFFERS),),
}


class BufferForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        for kind in KINDS if node.args else ():
            self.program.definition(node.func, (MODULE, f"{MODULE}{QUALIFIER}of_{kind}"))
        return None


def import_buffer(tree: ast.Module, given: Expansion) -> None:
    for stmt in tree.body:
        if loads_from(stmt, (MODULE,)) or (isinstance(stmt, ast.Import) and stmt.names[0].name == MODULE):
            raise error_at(stmt, Code.UNRESOLVED_IMPORT, BUILTIN, help_only("take the import out"))
    used = next((n for n in walk(tree) if isinstance(n, ast.Name) and n.id == MODULE), None)
    if used is not None and MODULE not in defined_names(tree):
        tree.body.insert(after_imports(tree.body), name_import(MODULE, MODULE, used))


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"ESCAPES": int("\\" in repr(bytearray(b"'")))},
    overloads={MODULE: ((f"{MODULE}{QUALIFIER}of", lambda call: bool(call.args)),)},
    variants=VARIANTS,
    natives=native_table({"bytearray_item": ((BYTES, INT), INT)}, (BUFFER,)),
    derived={name: changing(name) for name in CHANGES},
    headers=(Header(BUFFER),),
    forms=BufferForms,
    contained={MODULE: "$data"},
    class_rules={NAME: ClassRules(twin=TWIN, reads_as="$data")},
    stages=(Stage(Phase.WRITTEN, import_buffer),),
)
