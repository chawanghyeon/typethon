import ast

from typethon.syntax.annotation_parts import annotated_parts, unquoted
from typethon.syntax.walk import Transformer, walk

INOUT = "inout"
OWN = "own"
BORROW = "borrow"
MODES = (OWN, INOUT)
CONTRACTS = (*MODES, BORROW)


def contract_named(ann: ast.expr, names: tuple[str, ...]) -> tuple[str | None, ast.expr]:
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in names:
        return ann.value.id, ann.slice
    return None, ann


def contract_of(ann: ast.expr) -> tuple[str | None, ast.expr]:
    return contract_named(ann, MODES)


def mode_of(ann: ast.expr) -> str | None:
    return contract_of(ann)[0]


def written_contract(ann: ast.expr) -> tuple[str | None, ast.expr]:
    return contract_of(unquoted(annotated_parts(ann)[0]))


def take_result_contracts(tree: ast.AST) -> None:
    for node in walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            written, held = contract_named(unquoted(node.returns), (BORROW,))
            if written is not None:
                node.returns, node.type_comment = held, BORROW


class WithoutContracts(Transformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        written, held = contract_named(node, CONTRACTS)
        return self.generic_visit(node) if written is None else self.visit(held)


def without_contracts(node: ast.AST) -> ast.AST:
    return WithoutContracts().visit(node)


def hand_on_borrow(function: ast.FunctionDef, wrapper: ast.FunctionDef) -> None:
    function.type_comment, wrapper.type_comment = None, BORROW


def lend_unwritten(function: ast.FunctionDef) -> None:
    function.returns, function.type_comment = None, BORROW


def lends_unwritten(function: ast.FunctionDef) -> bool:
    return function.returns is None and function.type_comment == BORROW


def lends_result(node: ast.FunctionDef) -> bool:
    take_result_contracts(node)
    return node.type_comment == BORROW
