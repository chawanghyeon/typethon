import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Fix,
    error_at,
    help_only,
    inserted,
    replaced,
)
from typethon.syntax.astutil import (
    has_yield,
    is_coroutine,
    is_none,
    named,
    own_nodes,
    placed,
    source_text,
    subscripts,
    unquoted,
)
from typethon.syntax.walk import Transformer

GENERATOR_FORMS = {"Generator": ("Iterator", 3), "AsyncGenerator": ("AsyncIterator", 2)}


class GeneratorTypes(Transformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        form = next((n for n in GENERATOR_FORMS if named(node.value, (n,))), None)
        if form is None:
            return node
        iterator, size = GENERATOR_FORMS[form]
        parts = subscripts(node)
        if len(parts) not in (1, size) or not all(map(is_none, parts[1:])):
            sent = ", None" * (size - 1)
            raise error_at(
                node,
                Code.INVALID_TYPE_FORM,
                "a generator here takes nothing through `send` and returns nothing",
                help_only(f"write `{form}[T{sent}]` or `{iterator}[T]`"),
            )
        return placed(ast.Subscript(placed(ast.Name(iterator, ast.Load()), node.value), parts[0], ast.Load()), node)


def iterated_type(returns: ast.expr | None, asynchronous: bool = False) -> ast.expr | None:
    if isinstance(returns, ast.Subscript) and named(returns.value, (ITERATORS[asynchronous],)):
        return returns.slice
    return None


def yields(node: ast.FunctionDef) -> bool:
    return has_yield(own_nodes(node))


ITERATORS = {False: "Iterator", True: "AsyncIterator"}


WIDER_ITERATORS = ("Iterable", "Generator", "AsyncIterable", "AsyncGenerator")


def yielded_part(returns: ast.expr) -> ast.expr:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, WIDER_ITERATORS):
        return returns
    given = returns.slice
    return given.elts[0] if isinstance(given, ast.Tuple) and given.elts else given


def validate_generator(node: ast.FunctionDef, names: set[str], line: int) -> None:
    returns = node.returns
    if returns is None:
        return
    asynchronous = is_coroutine(node)
    iterator = ITERATORS[asynchronous]
    item = iterated_type(unquoted(returns), asynchronous)
    if item is not None and not yields(node):
        raise error_at(
            returns,
            Code.INVALID_GENERATOR,
            f"`{node.name}` returns an iterator but has no `yield`",
            help_only("an iterator comes only from calling a function that yields"),
        )
    if item is not None or not yields(node):
        return
    edits = [replaced(returns, f"{iterator}[{source_text(yielded_part(returns))}]")]
    if iterator not in names:
        edits.append(inserted(line, f"from collections.abc import {iterator}\n"))
    fix = Fix(f"annotate it `{iterator}[...]` of the type it yields", Applicability.UNSAFE, tuple(edits))
    what = "an async iterator" if asynchronous else "an iterator"
    raise error_at(returns, Code.INVALID_GENERATOR, f"`{node.name}` has `yield`, so calling it gives {what}", fix)
