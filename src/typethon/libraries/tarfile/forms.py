import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.zipfile.forms import WITHOUT_WITH, ArchiveForms, gives_buffer, option
from typethon.middle.types import CATCH_ALL
from typethon.syntax.astutil import placed
from typethon.syntax.calls import has_keyword
from typethon.syntax.expressions import is_none, named, string_literal
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.new_nodes import called_method, loaded, part_of

MODULE = "tarfile"
OPEN, ARCHIVE, TESTER = "open", "TarFile", "is_tarfile"
FILTERS = {"data_filter": "data", "tar_filter": "tar", "fully_trusted_filter": "fully_trusted"}
EXTRACTING = ("extract", "extractall")
READING, WRITING = ("r", ":"), ("w", "x")
PACKED = ("bz2", "xz", "zst")
WITH_ADVICE = 'write `with tarfile.open(fileobj=buffer, mode="w:gz") as tar:` with a buffer that a variable holds'
MODE_ADVICE = 'write the mode out, as `mode="r:gz"`, so it is known which way the buffer goes'
CONSTRUCTED = ("`TarFile` takes the name of a file here", "write `tarfile.open(fileobj=..., mode=...)` for a buffer")


def refusal(mode: str) -> tuple[str, str] | None:
    kind, _, packing = mode.replace("|", ":").partition(":")
    if packing in PACKED:
        return f"`tarfile` packs with gzip or not at all here, so it has no mode `{mode}`", 'write `"r:gz"` or `"w:gz"`'
    if "|" in mode:
        return f"`tarfile` has no stream mode `{mode}`", f'write `"{mode.replace("|", ":")}"`, which holds it in memory'
    if kind == "a":
        return "`tarfile` does not add to an archive that exists", 'write a new archive with mode `"w"`'
    return None


def opener(func: ast.expr) -> ast.expr | None:
    if reads_member(func, MODULE, OPEN):
        return func
    owner = func.value if isinstance(func, ast.Attribute) and func.attr == OPEN else None
    if isinstance(owner, ast.Attribute) and reads_member(owner, MODULE, ARCHIVE):
        return part_of(owner.value, OPEN, func)
    return None


def buffer_of(call: ast.Call) -> ast.expr | None:
    given = option(call, "fileobj", 2)
    return None if given is None or is_none(given) else given


def mode_of(call: ast.Call) -> str | None:
    given = option(call, "mode", 1)
    return "r" if given is None else string_literal(given)


def drop_buffer(call: ast.Call) -> None:
    call.args = [*call.args[:2], *call.args[3:]]
    call.keywords = [kw for kw in call.keywords if kw.arg != "fileobj"]


class TarForms(ArchiveForms):
    def visit_With(self, node: ast.With) -> ast.With:
        for item in reversed(node.items):
            self.fill(node, item)
        self.generic_visit(node)
        return node

    def fill(self, node: ast.With, item: ast.withitem) -> None:
        call, archive = item.context_expr, item.optional_vars
        owner = opener(call.func) if isinstance(call, ast.Call) else None
        if not isinstance(call, ast.Call) or owner is None or not isinstance(archive, ast.Name):
            return
        buffer, mode = buffer_of(call), mode_of(call) or ""
        if not isinstance(buffer, ast.Name) or not mode.startswith(WRITING) or refusal(mode) is not None:
            return
        self.check_unused(node, buffer.id)
        kept = self.stored(node, owner, archive.id, buffer)
        kept.handlers = [self.unfinished(node, archive.id)]
        node.body = [kept]
        item.context_expr = self.of_buffer(call, owner, buffer)

    def unfinished(self, node: ast.With, archive: str) -> ast.ExceptHandler:
        ended = placed(ast.Constant(False), node)
        stop = placed(ast.Expr(called_method(loaded(archive, node), "$finish", [ended], node)), node)
        again = placed(ast.Raise(None, None), node)
        return placed(ast.ExceptHandler(loaded(CATCH_ALL, node), None, [stop, again]), node)

    def of_buffer(self, call: ast.Call, owner: ast.expr, buffer: ast.expr) -> ast.Call:
        drop_buffer(call)
        return self.part(owner, "$from_buffer", [buffer, *call.args], call)

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        self.name_filter(node)
        if reads_member(node.func, MODULE, TESTER):
            name = option(node, "name", 0)
            tested = gives_buffer(name) or named(name, self.buffers)
            return self.part(node.func, "$of_buffer", node.args, node) if tested else node
        if reads_member(node.func, MODULE, ARCHIVE) and has_keyword(node, "fileobj"):
            self.errors.unsupported(node, *CONSTRUCTED)
        owner = opener(node.func)
        return node if owner is None else self.opened(node, owner)

    def opened(self, node: ast.Call, owner: ast.expr) -> ast.Call:
        node.func = owner
        mode, buffer = mode_of(node), buffer_of(node)
        problem = None if mode is None else refusal(mode)
        if problem is None and buffer is not None and mode is None:
            problem = "the mode of an archive in a buffer is written out", MODE_ADVICE
        if problem is None and buffer is not None and mode is not None and not mode.startswith(READING):
            problem = WITHOUT_WITH, WITH_ADVICE
        if problem is not None:
            self.errors.unsupported(node, *problem)
            return node
        if buffer is not None:
            return self.of_buffer(node, owner, buffer)
        drop_buffer(node)
        return node

    def name_filter(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Attribute) or node.func.attr not in EXTRACTING:
            return
        for kw in node.keywords:
            name = next((n for n in FILTERS if reads_member(kw.value, MODULE, n)), None)
            if kw.arg == "filter" and name is not None:
                kw.value = placed(ast.Constant(FILTERS[name]), kw.value)


def lower_archives(tree: ast.Module, errors: Diagnostics) -> None:
    rewrites_module(tree, MODULE, (OPEN, ARCHIVE, TESTER, *FILTERS), TarForms(errors), errors)
