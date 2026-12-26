import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.encoding_names import names_utf8
from typethon.middle.library import Expansion, Lowering, member_call
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin, keyword_items, sole_argument
from typethon.syntax.expressions import bool_literal, impure, is_none, string_literal
from typethon.syntax.import_forms import imports_module, member_path
from typethon.syntax.walk import Transformer

ARGV, EXIT = "sys.argv", "sys.exit"
MUTATORS = ("append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse")
ARGV_COPY = "`sys.argv` is a copy in typethon, so changing it changes nothing"
ARGV_HELP = "copy it into a list of your own first: `args = list(sys.argv)`"
STDIN, STDOUT = "sys.stdin", "sys.stdout"
STREAMS = (STDIN, STDOUT, "sys.stderr")
RECONFIGURE, HIDDEN = "reconfigure", "$reconfigure"
HANDLERS = (
    "strict",
    "ignore",
    "replace",
    "backslashreplace",
    "xmlcharrefreplace",
    "namereplace",
    "surrogateescape",
    "surrogatepass",
)
TAKES = {
    "encoding": 'only `"utf-8"`',
    "errors": "a name of CPython's error handlers",
    "newline": '`None`, `""` or `"\\n"`',
    "line_buffering": "a constant, a variable or a field",
    "write_through": "`True` or `False`",
}
READS = {**TAKES, "errors": 'only `"strict"`', "newline": "only `None`"}
OWNED = "a stream of an extension module belongs to the Python that imports the module"
OWNED_HELP = "call `reconfigure` in that Python code, and leave it out here"
ENCODING_HELP = 'read it in that Python code and pass it in, or write `"utf-8"`'
READ_HELP = "read `sys.stdin.buffer` and decode the bytes, as `sys.stdin.buffer.read().decode(...)`"
WRITE_HELP = "write the bytes yourself, as `sys.stdout.buffer.write(text.encode(...))`"
FLAG_HELP = {
    "line_buffering": "keep the value in a variable first and pass the variable",
    "write_through": "write `True` or `False`, and choose between two calls with an `if`",
}


def fits(name: str, value: ast.expr, reads: bool) -> bool:
    if is_none(value):
        return True
    if name == "encoding":
        return names_utf8(value)
    if name == "errors":
        return string_literal(value) in (("strict",) if reads else HANDLERS)
    if name == "newline":
        return not reads and string_literal(value) in ("", "\n")
    return not impure(value) if name == "line_buffering" else bool_literal(value) is not None


def checked_options(call: ast.Call, stream: str) -> dict[str, ast.expr]:
    given = keyword_items(call.keywords)
    if given is None or call.args or not set(given) <= set(TAKES):
        names = ", ".join(f"`{name}`" for name in TAKES)
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{RECONFIGURE}` takes the keywords {names}, once each")
    reads = stream == STDIN
    for name, value in given.items():
        if not fits(name, value, reads):
            taken = (READS if reads else TAKES)[name]
            message = f"`{name}` of `{stream}.{RECONFIGURE}` is {taken}, written out"
            advice = FLAG_HELP.get(name, READ_HELP if reads else WRITE_HELP)
            raise error_at(value, Code.INVALID_ARGUMENTS, message, help_only(advice))
    return given


class StreamTests(Transformer):
    def __init__(self, given: Expansion) -> None:
        self.given = given

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        reads = node.attr == "encoding" and isinstance(node.ctx, ast.Load)
        if not reads or member_path(node.value) not in STREAMS:
            return node
        if self.given.executable:
            return placed(ast.Constant("utf-8"), node)
        self.given.errors.unsupported(node, OWNED, ENCODING_HELP)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if not calls_builtin(node, "hasattr") or len(node.args) != 2 or string_literal(node.args[1]) != RECONFIGURE:
            return node
        return placed(ast.Constant(True), node) if member_path(node.args[0]) in STREAMS else node


def answer_streams(tree: ast.Module, given: Expansion) -> None:
    if not imports_module(tree, "sys"):
        return
    StreamTests(given).visit(tree)
    given.errors.settle(tree)


class Arguments(Transformer):
    def __init__(self, executable: bool) -> None:
        self.executable = executable

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        reads = member_path(node) == ARGV and isinstance(node.ctx, ast.Load)
        return member_call(node.value, "$argv", [], node) if reads else node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in MUTATORS and member_path(f.value) == ARGV:
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        self.generic_visit(node)
        if isinstance(f, ast.Attribute) and f.attr == RECONFIGURE and member_path(f.value) in STREAMS:
            return self.reconfigured(node, f.value)
        given = sole_argument(node)
        if given is not None and is_none(given) and member_path(f) == EXIT:
            node.args, node.keywords = [], []
        return node

    def reconfigured(self, node: ast.Call, stream: ast.expr) -> ast.expr:
        if not self.executable:
            raise error_at(node, Code.INVALID_CALL, OWNED, help_only(OWNED_HELP))
        name = member_path(stream)
        by_line = checked_options(node, name).get("line_buffering")
        wanted = name == STDOUT and by_line is not None and not is_none(by_line)
        assert isinstance(stream, ast.Attribute)
        return member_call(stream.value, HIDDEN, [by_line] if wanted and by_line is not None else [], node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if not isinstance(node.ctx, ast.Load) and member_path(node.value) == ARGV:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        self.generic_visit(node)
        return node


def lower(given: Lowering) -> Arguments:
    return Arguments(given.executable)
