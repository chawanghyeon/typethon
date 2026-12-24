import ast

from typethon.middle.library import Errors, Forms, Library, defined_in
from typethon.syntax.import_forms import module_named
from typethon.syntax.new_nodes import called_method

MODULE = "ast"
LITERAL = "literal_eval"
HOLDER = "json"


class AstForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name != LITERAL:
            return None
        self.program.require(HOLDER, MODULE)
        self.program.visit_given(node)
        node.func = self.program.definition(node.func, (MODULE, name))
        return called_method(module_named(HOLDER, node), "loads", [node], node)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    only_as={LITERAL: "as a call such as `ast.literal_eval(text)`, which gives an `Any` that holds the value"},
    forms=AstForms,
    errors=Errors({"SyntaxError": ("Exception",)}, after="AttributeError"),
)
