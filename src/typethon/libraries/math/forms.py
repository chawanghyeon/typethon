import ast

from typethon.middle.library import Expansion
from typethon.syntax.astutil import in_library
from typethon.syntax.calls import called_name, viewed
from typethon.syntax.import_forms import member_path
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import walk

TAKES_ITEMS = ("math.fsum", "math.prod")
VIEWS = ("items", "keys", "values")
READ_WHERE_WRITTEN = ("enumerate", "filter", "map", "range", "reversed", "zip")


def read_as_it_stands(e: ast.expr) -> bool:
    written = isinstance(e, ast.GeneratorExp | ast.Set | ast.Tuple) or called_name(e) in READ_WHERE_WRITTEN
    return written or viewed(e, VIEWS) is not None


def list_the_items(tree: ast.Module, given: Expansion) -> None:
    calls = [n for s in tree.body if not in_library(s) for n in walk(s) if isinstance(n, ast.Call)]
    for call in calls:
        if len(call.args) == 1 and member_path(call.func) in TAKES_ITEMS and read_as_it_stands(call.args[0]):
            call.args[0] = called("list", [call.args[0]], call.args[0])
