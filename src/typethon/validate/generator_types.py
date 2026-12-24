import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Fix,
    error_at,
    help_only,
    replaced,
)
from typethon.syntax.annotation_parts import subscripts, unquoted
from typethon.syntax.astutil import is_coroutine, placed, source_text
from typethon.syntax.expressions import is_none, named
from typethon.syntax.flow import has_yield
from typethon.syntax.walk import Transformer, own_nodes

GENERATOR_FORMS = {"Generator": ("Iterator", 3), "AsyncGenerator": ("AsyncIterator", 2)}
ITERATORS = {False: "Iterator", True: "AsyncIterator"}
GENERATORS = {False: "Generator", True: "AsyncGenerator"}


def gives_result(form: str, parts: list[ast.expr]) -> bool:
    return form == "Generator" and len(parts) == 3 and is_none(parts[1]) and not is_none(parts[2])


class GeneratorTypes(Transformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        form = next((n for n in GENERATOR_FORMS if named(node.value, (n,))), None)
        if form is None:
            return node
        iterator, size = GENERATOR_FORMS[form]
        parts = subscripts(node)
        if gives_result(form, parts):
            return node
        if len(parts) not in (1, size):
            sent = ", None" * (size - 1)
            advice = help_only(f"write `{form}[T{sent}]` or `{iterator}[T]`")
            raise error_at(node, Code.INVALID_TYPE_FORM, f"`{form}` takes 1 or {size} types here", advice)
        if len(parts) > 1 and not is_none(parts[1]):
            fix = Fix("write `None` for what it is sent", Applicability.UNSAFE, (replaced(parts[1], "None"),))
            raise error_at(parts[1], Code.INVALID_TYPE_FORM, "a generator here takes nothing through `send`", fix)
        return placed(ast.Subscript(placed(ast.Name(iterator, ast.Load()), node.value), parts[0], ast.Load()), node)


def iterated_type(returns: ast.expr | None, asynchronous: bool = False) -> ast.expr | None:
    if not isinstance(returns, ast.Subscript):
        return None
    if named(returns.value, (ITERATORS[asynchronous],)):
        return returns.slice
    return subscripts(returns)[0] if named(returns.value, (GENERATORS[asynchronous],)) else None


def result_part(returns: ast.expr) -> ast.expr | None:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, ("Generator",)):
        return None
    parts = subscripts(returns)
    return parts[2] if gives_result("Generator", parts) else None


def yields(node: ast.FunctionDef) -> bool:
    return has_yield(own_nodes(node))


WIDER_ITERATORS = ("Iterable", "Generator", "AsyncIterable", "AsyncGenerator")


def yielded_part(returns: ast.expr) -> ast.expr:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, WIDER_ITERATORS):
        return returns
    given = returns.slice
    return given.elts[0] if isinstance(given, ast.Tuple) and given.elts else given


def returns_itself(node: ast.FunctionDef) -> bool:
    given = [n.value for n in own_nodes(node) if isinstance(n, ast.Return)]
    receiver = [a.arg for a in node.args.args[:1]]
    ends = isinstance(node.body[-1], ast.Return) and len(given) == 1 and named(given[0], receiver)
    return node.name == "__iter__" and ends and not yields(node)


def validate_generator(node: ast.FunctionDef, names: set[str]) -> None:
    returns = node.returns
    if returns is None:
        return
    asynchronous = is_coroutine(node)
    iterator = ITERATORS[asynchronous]
    item = iterated_type(unquoted(returns), asynchronous)
    if item is not None and not yields(node) and not returns_itself(node):
        raise error_at(
            returns,
            Code.INVALID_GENERATOR,
            f"`{node.name}` returns an iterator but has no `yield`",
            help_only("an iterator comes only from calling a function that yields"),
        )
    if item is not None or not yields(node):
        return
    edit = replaced(returns, f"{iterator}[{source_text(yielded_part(returns))}]")
    needs = () if iterator in names else (("collections.abc", iterator),)
    fix = Fix(f"annotate it `{iterator}[...]` of the type it yields", Applicability.UNSAFE, (edit,), needs)
    what = "an async iterator" if asynchronous else "an iterator"
    raise error_at(returns, Code.INVALID_GENERATOR, f"`{node.name}` has `yield`, so calling it gives {what}", fix)
