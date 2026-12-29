import ast

from typethon.middle.library import Forms, Library, Picked, Variant, defined_in, internal_name
from typethon.middle.types import FLOAT, INT
from typethon.syntax.calls import has_keyword

MODULE = "bisect"
FINDING = ("bisect", "bisect_left", "bisect_right")
SEARCHES = (*FINDING, "insort", "insort_left", "insort_right")


def keyed(call: ast.Call) -> bool:
    return has_keyword(call, "key")


def by_number(name: str) -> tuple[Variant, ...]:
    return (Variant(internal_name(MODULE, f"{name}_number"), 1, "x", Picked.TYPE, (INT, FLOAT)),)


class BisectForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name in FINDING and not keyed(node):
            self.program.internal((MODULE, f"{name}_number"), name)
            self.program.definition(node.func, (MODULE, f"{name}_number"))
        return None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    overloads={name: ((f"{name}_key", keyed),) for name in SEARCHES},
    variants={internal_name(MODULE, name): by_number(name) for name in FINDING},
    forms=BisectForms,
)
