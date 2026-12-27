import ast

from typethon.libraries.zipfile.library import OLD_PAGE
from typethon.middle.library import Forms, Library, defined_in
from typethon.syntax.calls import keyword_values, starred
from typethon.syntax.expressions import impure, is_none, string_literal
from typethon.syntax.new_nodes import called_method

MODULE, ZIPFILE = "shutil", "zipfile"
COPIED = ("fsrc", "fdst", "length")
SIZED_BY_CALL = "`length` of `copyfileobj` is a number or a variable: write `size = ...` on the line before"
STOPS = (
    "`rmtree` calls no function for an error: write `ignore_errors=True`, or a `try` around the call with "
    "`except OSError`"
)
FORMAT_AT = {"make_archive": 1, "unpack_archive": 2}
BY_TARFILE = {
    "make_archive": 'with tarfile.open(name, "w:gz") as tar: tar.add(folder, arcname=".")',
    "unpack_archive": "with tarfile.open(name) as tar: tar.extractall(folder)",
}
HANDLERS = ("onerror", "onexc")


def format_of(node: ast.Call, name: str) -> ast.expr | None:
    at = FORMAT_AT[name]
    return node.args[at] if len(node.args) > at else keyword_values(node).get("format")


class ShutilForms(Forms):
    def start(self, tree: ast.Module) -> None:
        self.program.internal((MODULE, "terminal_size"), "os.terminal_size")

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name in FORMAT_AT:
            return self.archive(node, name)
        if name == "rmtree":
            return self.removal(node)
        return self.copied(node) if name == "copyfileobj" else None

    def archive(self, node: ast.Call, name: str) -> ast.expr | None:
        kind = format_of(node, name)
        if kind is None or is_none(kind) or string_literal(kind) == "zip":
            return None
        only = f'`{name}` takes the format `"zip"`, written out; for a tar file write `{BY_TARFILE[name]}`'
        return self.program.refused(kind, only)

    def removal(self, node: ast.Call) -> ast.expr | None:
        given = keyword_values(node)
        handler = next((given[name] for name in HANDLERS if name in given), None)
        if handler is None and len(node.args) > 2:
            handler = node.args[2]
        return None if handler is None else self.program.refused(handler, STOPS)

    def copied(self, node: ast.Call) -> ast.expr | None:
        if starred(node.args):
            return None
        given = dict(zip(COPIED, node.args, strict=False)) | keyword_values(node)
        if not {"fsrc", "fdst"} <= set(given) <= set(COPIED) or len(given) != len(node.args) + len(node.keywords):
            return None
        length = given.get("length")
        if length is not None and impure(length):
            return self.program.refused(length, SIZED_BY_CALL)
        source, target = (self.program.visit(given[part]) for part in COPIED[:2])
        return called_method(target, "write", [called_method(source, "read", [], node)], node)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"OLD_PAGE": OLD_PAGE},
    same_as={
        "BadZipFile": (ZIPFILE, "BadZipFile"),
        "BadZipfile": (ZIPFILE, "BadZipFile"),
        "error": (ZIPFILE, "BadZipFile"),
        "zlib_error": ("zlib", "error"),
        "struct_error": ("struct", "error"),
    },
    forms=ShutilForms,
    only_as={"copyfileobj": "as a call such as `shutil.copyfileobj(source, target)`"},
)
