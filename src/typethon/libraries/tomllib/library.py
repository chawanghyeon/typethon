import ast

from typethon.middle.library import Forms, Library, defined_in
from typethon.syntax.calls import sole_argument
from typethon.syntax.import_forms import module_named
from typethon.syntax.new_nodes import called_method

MODULE = "tomllib"
JSON = "json"
LOADS = "loads"


class TomllibForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == LOADS:
            return self.document(node)
        file = sole_argument(node, alone=False) if name == "load" else None
        if file is None:
            return None
        node.args = [called_method(called_method(file, "read", [], node), "decode", [], node)]
        return self.document(node)

    def document(self, node: ast.Call) -> ast.expr:
        self.program.visit_given(node)
        node.func = self.program.definition(node.func, (MODULE, LOADS))
        self.program.require(JSON, MODULE)
        return called_method(module_named(JSON, node), LOADS, [node], node)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    only_as={
        LOADS: "as a call such as `tomllib.loads(text)`, which gives an `Any` that holds the document",
        "load": 'as a call such as `tomllib.load(f)` of a file opened with `open(path, "rb")`',
    },
    forms=TomllibForms,
)
