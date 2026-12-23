import ast

from typethon.middle.library import Library, defined_in
from typethon.syntax.astutil import has_keyword


def keyed(call: ast.Call) -> bool:
    return has_keyword(call, "key") or len(call.args) + len(call.keywords) == 3


LIBRARY = Library(
    "heapq",
    sources=defined_in("heapq"),
    overloads={"nsmallest": (("nsmallest_key", keyed),), "nlargest": (("nlargest_key", keyed),)},
)
