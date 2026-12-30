import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Edit, Fix, error_at, help_only, replaced
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.expressions import named, same_expression
from typethon.syntax.imports import drop_imports
from typethon.syntax.statements import called_statement
from typethon.syntax.walk import Transformer, visit_items

NAME = "assert_never"
MISPLACED = (
    f"`{NAME}(x)` stands alone in the last `case _:` of a `match`, where the compiler checks that the cases before it "
    "cover every value"
)
ELSEWHERE = "write the tests as a `match` that ends in it, or raise where it stands"
TEXT = "Expected code to be unreachable, but got: "


def never_given(stmt: ast.stmt) -> ast.expr | None:
    call = called_statement(stmt)
    return sole_argument(call) if call is not None and called_name(call) == NAME else None


def raised_in_place(stmt: ast.stmt, given: ast.expr) -> Edit:
    return replaced(stmt, f'raise AssertionError(f"{TEXT}{{{source_text(given)}!r}}")')


def takes_every_value(pattern: ast.pattern | None) -> bool:
    if pattern is None:
        return True
    return isinstance(pattern, ast.MatchAs) and takes_every_value(pattern.pattern)


def is_closing(case: ast.match_case, subject: ast.expr) -> bool:
    given = never_given(case.body[0]) if len(case.body) == 1 and case.guard is None else None
    if given is None or not takes_every_value(case.pattern):
        return False
    captured = {case.pattern.name or ""} if isinstance(case.pattern, ast.MatchAs) else set[str]()
    return named(given, captured) or same_expression(given, subject)


class Unreached(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def refuse(self, node: ast.AST, fix: Fix) -> None:
        with self.errors.within():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, MISPLACED, fix)

    def visit_Match(self, node: ast.Match) -> ast.Match:
        if len(node.cases) > 1 and is_closing(node.cases[-1], node.subject):
            node.cases.pop()
        self.generic_visit(node)
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.Expr:
        given = never_given(node)
        if given is not None:
            self.refuse(node, Fix(ELSEWHERE, Applicability.UNSAFE, (raised_in_place(node, given),)))
            return node
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id == NAME:
            self.refuse(node, help_only(ELSEWHERE))
        return node


def check_unreached(tree: ast.Module, errors: Diagnostics) -> None:
    if drop_imports(tree, lambda i: i.absolute and i.module == "typing" and i.name == NAME):
        visit_items(tree, Unreached(errors), errors)
