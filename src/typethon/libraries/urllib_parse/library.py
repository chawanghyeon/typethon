import ast

from typethon.middle.library import Library, defined_in
from typethon.syntax.expressions import is_false

MODULE = "urllib.parse"


def sequences_given(call: ast.Call) -> bool:
    given = [k.value for k in call.keywords if k.arg == "doseq"] + call.args[1:2]
    return not all(map(is_false, given))


LIBRARY = Library(MODULE, sources=defined_in(MODULE), overloads={"urlencode": (("urlencode__doseq", sequences_given),)})
