import ast
import urllib.robotparser

from typethon.middle.library import Expansion, Library, Phase, Stage, defined_in
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import module_import

MODULE = "urllib.robotparser"


def keeps_empty_query() -> bool:
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(["User-agent: *", "Disallow: /a?"])
    return not rules.can_fetch("typethon", "/a?")


def opens_urls(tree: ast.Module, given: Expansion) -> None:
    stmt = next((i.statement for i in imports_in(tree) if i.absolute and i.module == MODULE), None)
    if stmt is not None:
        tree.body.insert(tree.body.index(stmt), module_import("urllib.request", stmt))


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "MERGES": int(hasattr(urllib.robotparser, "merge_entries")),
        "KEEPS_EMPTY": int(keeps_empty_query()),
    },
    stages=(Stage(Phase.DECORATED, opens_urls),),
)
