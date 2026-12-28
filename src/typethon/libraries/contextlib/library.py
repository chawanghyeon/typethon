import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.contextlib.forms import MODULE, REDIRECT_INTO, lower_contextlib
from typethon.middle.library import Library, Phase, Site, Stage, internal_name
from typethon.middle.types import ClassT, DynT, Type, show
from typethon.syntax.astutil import placed

IO_FILES = tuple(internal_name("io", name) for name in ("TextIO", "TextIOWrapper", "StringIO"))
FILES = {*IO_FILES, internal_name("gzip", "GzipText"), internal_name("getpass", "Screen")}
OWN_WRITER = help_only(
    "redirect into `buf = io.StringIO()` and hand the text on after the `with`, as in `out.write(buf.getvalue())`, or "
    "write `print(..., file=out)` where the text is printed"
)


def takes_printed(e: ast.expr, name: str, shown: str) -> None:
    if name not in FILES:
        message = f"`redirect_stdout` takes an `io.StringIO` or an open text file, got {shown}"
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, OWN_WRITER)


def redirect_into(site: Site, e: ast.Call, expected: Type | None) -> Type:
    [method] = e.args
    assert isinstance(method, ast.Attribute)
    into = method.value
    t = site.base_type(into)
    takes_printed(into, t.name if isinstance(t, ClassT | DynT) else "", show(t))
    if isinstance(t, DynT):
        site.for_each_held(t.name, into, lambda name: takes_printed(into, name, name))
    return site.rewritten_call(e, placed(ast.Call(method, [], []), e))


LIBRARY = Library(
    MODULE,
    functions={REDIRECT_INTO: redirect_into},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_contextlib(tree, given.errors)),),
)
