import ast
import re
from collections.abc import Iterator, Mapping

from typethon.middle.library import Expansion
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import Transformer, walk

MODULE = "locale"
SETLOCALE = "setlocale"
DATED = ("LC_ALL", "LC_TIME")
UNDATED = ("LC_COLLATE", "LC_CTYPE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC")
PLAIN = ("C", "POSIX", "C.UTF-8")
CALENDAR = ("day_abbr", "day_name", "month_abbr", "month_name")
FORMAT_AT = {"strftime": 0, "strptime": 1}
LOCAL_PARTS = re.compile(r"%(?:[-_^#0]*[aAbBchpPrxX+]|[EO])")
READ_BACK = "`locale.setlocale` without a locale reads one that typethon does not keep"
READ_BACK_ADVICE = 'give the locale, `locale.setlocale(locale.LC_ALL, "")`, and keep the name it returns'
OUTSIDE = "an extension module does not change the locale of the Python program that imports it"
OUTSIDE_ADVICE = "call `locale.setlocale` in that program"
LANGUAGE = (
    "after this call CPython writes the names of days and months in the language of the locale, and typethon always "
    "in English; this program writes or reads such a name"
)
LANGUAGE_ADVICE = "take the call out, or write dates with numbers, as `%Y-%m-%d %H:%M:%S` does"


def dates_in(tree: ast.Module) -> Iterator[ast.expr]:
    for node in walk(tree):
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            yield node.format_spec
        elif isinstance(node, ast.Call):
            at = FORMAT_AT.get(last_name(node.func) or "", len(node.args))
            yield from node.args[at : at + 1]
            yield from (k.value for k in node.keywords if k.arg == "datefmt")


def is_local(e: ast.expr, constants: Mapping[str, ast.expr | None]) -> bool:
    given = constants.get(e.id) if isinstance(e, ast.Name) else e
    if given is None or is_none(given):
        return given is None
    if isinstance(given, ast.JoinedStr):
        return any(LOCAL_PARTS.search(text) for part in given.values if (text := string_literal(part)) is not None)
    text = string_literal(given)
    return text is None or LOCAL_PARTS.search(text) is not None


def writes_names(tree: ast.Module) -> bool:
    constants = {
        name: s.value
        for s in tree.body
        if isinstance(s, ast.Assign | ast.AnnAssign) and (name := assigned_name(s)) is not None
    }
    if any(last_name(n) in CALENDAR for n in walk(tree) if isinstance(n, ast.Name | ast.Attribute)):
        return True
    return any(is_local(e, constants) for e in dates_in(tree))


class LocaleCalls(Transformer):
    def __init__(self, tree: ast.Module, given: Expansion) -> None:
        self.given = given
        self.errors = given.errors
        self.named = writes_names(tree)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if reads_member(node.func, MODULE, SETLOCALE):
            self.check(node, [*node.args, *(k.value for k in node.keywords)])
        return node

    def check(self, node: ast.Call, given: list[ast.expr]) -> None:
        if not self.given.executable:
            self.errors.unsupported(node, OUTSIDE, OUTSIDE_ADVICE)
        elif len(given) < 2 or is_none(given[1]):
            self.errors.unsupported(node, READ_BACK, READ_BACK_ADVICE)
        elif self.named and string_literal(given[1]) not in PLAIN and last_name(given[0]) not in UNDATED:
            self.errors.unsupported(node, LANGUAGE, LANGUAGE_ADVICE)


def check_locale(tree: ast.Module, given: Expansion) -> None:
    rewrites_module(tree, MODULE, (SETLOCALE, *DATED, *UNDATED), LocaleCalls(tree, given), given.errors)
