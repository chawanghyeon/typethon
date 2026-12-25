import ast

from typethon.middle.library import Forms, Library, defined_in
from typethon.syntax.new_nodes import called_method

MODULE = "shutil"


class ShutilForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name != "copyfileobj" or len(node.args) < 2 or node.keywords:
            return None
        source, target = (self.program.visit(a) for a in node.args[:2])
        return called_method(target, "write", [called_method(source, "read", [], node)], node)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    forms=ShutilForms,
    only_as={"copyfileobj": "as a call such as `shutil.copyfileobj(source, target)`"},
)
