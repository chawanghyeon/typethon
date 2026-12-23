import ast

from typethon.middle.library import Library, defined_in
from typethon.syntax.astutil import has_keyword

SEARCHES = ("bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right")


def keyed(call: ast.Call) -> bool:
    return has_keyword(call, "key")


LIBRARY = Library(
    "bisect", sources=defined_in("bisect"), overloads={name: ((f"{name}_key", keyed),) for name in SEARCHES}
)
