import ast
from os.path import abspath, dirname

from typethon.diagnostics.errors import Diagnostics, top_of
from typethon.middle.library import Expansion
from typethon.syntax.arguments import Mismatch, Parameters, bind
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.walk import Transformer

MODULE = "dotenv"
FIND, VALUES, LOAD = "find_dotenv", "dotenv_values", "load_dotenv"
FIRST = ("dotenv_path", "stream", "verbose")
CALLS = {
    FIND: Parameters(("filename", "raise_error_if_not_found", "usecwd")),
    VALUES: Parameters((*FIRST, "interpolate", "encoding")),
    LOAD: Parameters((*FIRST, "override", "interpolate", "encoding")),
}
BESIDE = "beside"
ENCODINGS = ("utf-8", "utf8", "utf-8-sig")
ENCODING = "typethon reads a `.env` file as UTF-8"
STREAM = "`stream` of `dotenv` is not supported", "write the text to a file and pass its path as `dotenv_path`"
OUTSIDE = "`load_dotenv` changes `os.environ`, of which the Python that imports an extension module keeps a copy"
OUTSIDE_ADVICE = "call `load_dotenv` in the Python code, or read the file with `dotenv_values`"


class DotenvForms(Transformer):
    def __init__(self, errors: Diagnostics, executable: bool) -> None:
        self.errors = errors
        self.executable = executable

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        name = next((name for name in CALLS if reads_member(node.func, MODULE, name)), None)
        if name is None:
            return node
        if name == LOAD and not self.executable:
            self.errors.unsupported(node, OUTSIDE, OUTSIDE_ADVICE)
        bound = bind(node, CALLS[name])
        if isinstance(bound, Mismatch):
            return node
        self.check(bound.given)
        node.keywords = [kw for kw in node.keywords if kw.arg != "encoding"]
        folder = placed(ast.Constant(self.folder_of(node)), node)
        node.keywords.append(placed(ast.keyword(BESIDE, folder), node))
        return node

    def check(self, given: dict[str, ast.expr]) -> None:
        encoding, stream = given.get("encoding"), given.get("stream")
        if encoding is not None and not is_none(encoding) and string_literal(encoding) not in ENCODINGS:
            self.errors.unsupported(encoding, ENCODING, "leave `encoding` out")
        if stream is not None and not is_none(stream):
            self.errors.unsupported(stream, *STREAM)

    def folder_of(self, node: ast.Call) -> str:
        path = top_of(self.errors.tops, vars(node).get("file")).path
        return dirname(abspath(path)) if path else ""


def lower_dotenv(tree: ast.Module, given: Expansion) -> None:
    rewrites_module(tree, MODULE, tuple(CALLS), DotenvForms(given.errors, given.executable), given.errors)
