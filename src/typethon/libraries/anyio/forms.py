import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import named
from typethon.syntax.import_forms import dropped_imports, imports_module, module_reads, plain_import, reads_module
from typethon.syntax.walk import check_items, walk

MODULE = "anyio"
ASYNCIO = "asyncio"
MAPPED = ("sleep",)
WHY = "typethon runs on asyncio, and only `anyio.sleep` has the same meaning there"


def read_as_asyncio(stmt: ast.stmt) -> None:
    reads = module_reads(stmt, MODULE)
    own = {id(r.value) for r in reads}
    for node in walk(stmt):
        if reads_module(node, MODULE) and id(node) not in own:
            raise error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `anyio` as a value: {WHY}")
    for read in reads:
        if read.attr not in MAPPED:
            raise error_at(
                read,
                Code.UNRESOLVED_IMPORT,
                f"typethon has no `anyio.{read.attr}`: {WHY}",
                help_only("write `asyncio.sleep(...)` for `anyio.sleep(...)`"),
            )
        assert named(read.value, (MODULE,))
        read.value.id = ASYNCIO


def lower_anyio(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    check_items(tree, read_as_asyncio, errors)
    bound = any(plain_import(s, ASYNCIO) for s in tree.body)
    dropped = dropped_imports(tree, MODULE)
    if dropped is None:
        return
    start, anchor = dropped
    if not bound:
        tree.body.insert(start, placed(ast.Import([placed(ast.alias(ASYNCIO), anchor)]), anchor))
