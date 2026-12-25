import ast
import urllib.robotparser

from typethon.middle.library import Expansion, Library, Phase, Stage, defined_in
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import module_import

MODULE = "urllib.robotparser"
OUTSIDE = "`urllib.robotparser` is not available in an extension module, because its `read` sends a request"
OUTSIDE_ADVICE = "ask `can_fetch` in the Python code that imports the module, and pass the answer to it"


def keeps_empty_query() -> bool:
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(["User-agent: *", "Disallow: /a?"])
    return not rules.can_fetch("typethon", "/a?")


def opens_urls(tree: ast.Module, given: Expansion) -> None:
    stmt = next((i.statement for i in imports_in(tree) if i.absolute and i.module == MODULE), None)
    if stmt is None:
        return
    if given.executable:
        tree.body.insert(tree.body.index(stmt), module_import("urllib.request", stmt))
        return
    given.errors.unsupported(stmt, OUTSIDE, OUTSIDE_ADVICE)
    given.errors.settle(tree)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "MERGES": int(hasattr(urllib.robotparser, "merge_entries")),
        "KEEPS_EMPTY": int(keeps_empty_query()),
    },
    stages=(Stage(Phase.DECORATED, opens_urls),),
)
