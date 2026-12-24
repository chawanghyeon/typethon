import ast

from typethon.middle.library import Library, Refusal, defined_in
from typethon.syntax.expressions import is_none

MODULE = "difflib"
HTML_DIFF = (
    "`difflib.HtmlDiff` writes pages of HTML, which typethon does not have; write the lines of `ndiff` "
    "or `unified_diff`"
)
DIFF_BYTES = (
    "`difflib.diff_bytes` takes a generator function as a value, which typethon does not have; decode both files "
    "and call `unified_diff` or `context_diff`"
)


def names_given(call: ast.Call) -> set[str | None]:
    return {keyword.arg for keyword in call.keywords}


def has_sequences(call: ast.Call) -> bool:
    return len(call.args) > 1 or not names_given(call).isdisjoint(("a", "b"))


def keeps_all(call: ast.Call) -> bool:
    if not has_sequences(call):
        return False
    if call.args and is_none(call.args[0]):
        call.args = call.args[1:]
        return True
    call.keywords = [k for k in call.keywords if k.arg != "isjunk" or not is_none(k.value)]
    return not call.args and "isjunk" not in names_given(call)


def filters_characters(call: ast.Call) -> bool:
    return len(call.args) > 3 or "charjunk" in names_given(call)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    overloads={
        "SequenceMatcher": (("SequenceMatcher__of", keeps_all), ("SequenceMatcher__junk", has_sequences)),
        "ndiff": (("ndiff__charjunk", filters_characters),),
    },
    refused={
        f"{MODULE}.HtmlDiff": Refusal(HTML_DIFF),
        f"{MODULE}.diff_bytes": Refusal(DIFF_BYTES),
    },
)
