import ast
from collections.abc import Callable, Iterator
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Edit, Fix, error_at, help_only, span_of
from typethon.libraries.python_packages.told import Function, Reader
from typethon.middle.library import Known
from typethon.syntax.arguments import keyword_defaults, positional_defaults
from typethon.syntax.astutil import source_text

DEFAULT = "default"
INSIDE = "write the object into the type, as `Annotated[TYPE, OBJECT]`, and the plain default after it"


def names_default(call: ast.Call, held: Callable[[str], ast.expr | None]) -> bool:
    answer = Reader(Known(held, {})).value(call.func) or ()
    firsts = [positional_defaults(n.args)[:1] for part in answer if isinstance(part, Function) for n in part.nodes]
    return bool(firsts) and all(first and first[0][0].arg == DEFAULT for first in firsts)


def plain_default(call: ast.Call) -> ast.expr | None:
    given = [*call.args[:1], *(k.value for k in call.keywords if k.arg == DEFAULT)]
    needed = not given or (isinstance(given[0], ast.Constant) and given[0].value is ...)
    return None if needed else given[0]


def without_default(call: ast.Call) -> str:
    named = [k for k in call.keywords if k.arg != DEFAULT]
    parts = [*map(source_text, call.args[1:]), *(f"{k.arg}={source_text(k.value)}" for k in named)]
    return f"{source_text(call.func)}({', '.join(parts)})"


def moved(p: ast.arg, default: ast.expr, call: ast.Call, after: bool) -> Fix:
    plain = any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords)
    value = plain_default(call)
    if p.annotation is None or plain or (value is None and after):
        return help_only(INSIDE)
    written = f"{p.arg}: Annotated[{source_text(p.annotation)}, {without_default(call)}]"
    written += "" if value is None else f" = {source_text(value)}"
    end = span_of(default)
    edit = Edit(replace(span_of(p), end_line=end.end_line, end_col=end.end_col), written)
    return Fix(f"write `{written}`", Applicability.UNSAFE, (edit,), (("typing", "Annotated"),))


def marked_defaults(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    opened: Callable[[ast.expr], bool],
    held: Callable[[str], ast.expr | None],
) -> Iterator[CompileError]:
    after = False
    for p, default in [*positional_defaults(node.args), *keyword_defaults(node.args)]:
        if default is None or not opened(default):
            after = after or default is not None
            continue
        made = held(default.id) if isinstance(default, ast.Name) else default
        call = made if isinstance(made, ast.Call) and names_default(made, held) else None
        fix = help_only(INSIDE) if call is None else moved(p, default, call, after and p not in node.args.kwonlyargs)
        after = after or call is None or plain_default(call) is not None
        message = f"the default of `{p.arg}` is an object of a Python package, not a value of its type"
        yield error_at(default, Code.PACKAGE_OBJECT, message, fix)
