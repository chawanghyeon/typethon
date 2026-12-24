import ast
import codecs
import encodings
import encodings.aliases
import pkgutil
from collections.abc import Iterable
from functools import cache

from typethon.middle.library import Forms, Rewriting
from typethon.syntax.arguments import Bound, Parameters, bind
from typethon.syntax.astutil import placed
from typethon.syntax.calls import keyword_values, sole_argument, starred
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.new_nodes import called, constants_at, part_of
from typethon.syntax.walk import walk

MODULE = "codecs"
OPEN = "open"
READER, DECODER = "StreamReaderWriter", "IncrementalDecoder"
UTF8 = "utf-8"
TEXT_CODECS = (UTF8, "ascii", "iso8859-1")
HANDLERS = ("strict", "ignore", "replace")
CODED = Parameters(("obj", "encoding", "errors"), required=("obj",))
OPENED = Parameters(("filename", "mode", "encoding", "errors", "buffering"), required=("filename",))
BYTE_CODECS = {
    "hex": "write `binascii.hexlify(data)` or `binascii.unhexlify(data)`",
    "base64": "write `binascii.b2a_base64(data)` or `binascii.a2b_base64(data)`",
    "zlib": "write `zlib.compress(data)` or `zlib.decompress(data)`",
}
MADE_BY = {
    "CodecInfo": "`codecs.lookup(name)`",
    READER: '`codecs.open(path, "r", "utf-8")`',
    DECODER: '`codecs.getincrementaldecoder("utf-8")()`',
}
DECODER_CALLED = 'call the decoder where it is picked, as `codecs.getincrementaldecoder("utf-8")()`'
DECODER_CODEC = 'typethon has the incremental decoder of utf-8, written as `codecs.getincrementaldecoder("utf-8")`'
HANDLER = "`errors` of a decoder or a file of `codecs` is written out as 'strict', 'ignore' or 'replace'"
PLAIN_OPEN = "`codecs.open` without an encoding is the builtin: write `open(path, mode)`"
OPEN_MODE = "the mode of `codecs.open` is a string literal"
OPEN_CODEC = "`codecs.open` takes utf-8, ascii or latin-1, written out as a string literal"
OPEN_BUFFERING = "`codecs.open` does not take `buffering`: leave it out"


def codec_named(name: str) -> str:
    try:
        return codecs.lookup(name).name
    except (LookupError, ValueError):
        return ""


def codec_of(encoding: ast.expr | None) -> str:
    return codec_named((None if encoding is None else string_literal(encoding)) or "")


def rows(keys: Iterable[str]) -> list[str]:
    return [f"{key} {name}" for key in sorted(keys) if (name := codec_named(key))]


@cache
def codec_table() -> str:
    aliases = encodings.aliases.aliases.keys()
    modules = {found.name for found in pkgutil.iter_modules(encodings.__path__)} - aliases
    return "\n".join(["", *rows(aliases), "", *rows(modules), ""])


def odd_handler(errors: ast.expr | None) -> bool:
    return errors is not None and string_literal(errors) not in HANDLERS


def open_problem(given: dict[str, ast.expr]) -> str | None:
    encoding, mode = given.get("encoding"), given.get("mode")
    if encoding is None or is_none(encoding):
        return PLAIN_OPEN
    if mode is not None and string_literal(mode) is None:
        return OPEN_MODE
    if codec_of(encoding) not in TEXT_CODECS:
        return OPEN_CODEC
    if odd_handler(given.get("errors")):
        return HANDLER
    return OPEN_BUFFERING if "buffering" in given else None


class CodecForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        self.called = {n.func: n for n in walk(tree) if isinstance(n, ast.Call)}

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name in MADE_BY:
            return self.program.refused(node, f"`codecs.{name}` is made by {MADE_BY[name]}")
        if name == "getincrementaldecoder":
            return self.decoder(node)
        if name == "lookup":
            return self.looked_up(node)
        if name in ("encode", "decode"):
            return self.coded(node, name)
        return self.opened(node) if name == OPEN else None

    def arguments(self, node: ast.Call, params: Parameters) -> dict[str, ast.expr] | None:
        self.program.visit_given(node)
        found = None if starred(node.args) else bind(node, params)
        return found.given if isinstance(found, Bound) else None

    def coded(self, node: ast.Call, name: str) -> ast.expr | None:
        given = self.arguments(node, CODED)
        if given is None:
            return None
        advice = BYTE_CODECS.get(codec_of(given.get("encoding")))
        if advice is not None:
            return self.program.refused(node, f"`codecs.{name}` works with the codecs of a text: {advice}")
        method = part_of(given.pop("obj"), name, node)
        keywords = [placed(ast.keyword(key, value), value) for key, value in given.items()]
        return placed(ast.Call(method, [], keywords), node)

    def looked_up(self, node: ast.Call) -> ast.expr | None:
        if sole_argument(node) is None:
            return None
        self.program.visit_given(node)
        node.func = self.program.definition(node.func, (MODULE, "lookup"))
        node.args += constants_at([codec_table()], node)
        return node

    def decoder(self, node: ast.Call) -> ast.expr:
        made = self.called.get(node)
        if made is None:
            return self.program.refused(node, DECODER_CALLED)
        if codec_of(sole_argument(node)) != UTF8:
            return self.program.refused(node, DECODER_CODEC)
        if odd_handler(made.args[0] if made.args else keyword_values(made).get("errors")):
            return self.program.refused(node, HANDLER)
        return self.program.definition(node, (MODULE, DECODER))

    def opened(self, node: ast.Call) -> ast.expr | None:
        given = self.arguments(node, OPENED)
        if given is None:
            return None
        problem = open_problem(given)
        if problem is not None:
            return self.program.refused(node, problem)
        encoding = given["encoding"]
        mode = (string_literal(given["mode"]) or "") if "mode" in given else "r"
        codec, strict, binary = constants_at([codec_of(encoding), HANDLERS[0], mode.replace("b", "") + "b"], node)
        file = called(OPEN, [given["filename"], binary], node)
        maker = self.program.definition(node.func, (MODULE, READER))
        return placed(ast.Call(maker, [file, encoding, codec, given.get("errors", strict)], []), node)
