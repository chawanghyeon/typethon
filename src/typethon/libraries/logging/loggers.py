import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.lowering.templates import printf
from typethon.middle.format_spec import wrap_field, written_repr
from typethon.middle.library import CallCheck, Site, internal_name
from typethon.middle.types import FLOAT, Type
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred
from typethon.syntax.expressions import string_literal
from typethon.syntax.new_nodes import called, constants_at

LOG_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40, "critical": 50, "fatal": 50, "exception": 40}
LEVELS = (*LOG_LEVELS, "log")
RECORD = internal_name("logging", "record_message")


def check_keywords(node: ast.Call, attr: str) -> None:
    for kw in node.keywords:
        if kw.arg != "exc_info" or not isinstance(kw.value, ast.Constant) or type(kw.value.value) is not bool:
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{attr}` takes no keyword but `exc_info=True`")


def level_and_rest(node: ast.Call, attr: str) -> tuple[ast.expr, list[ast.expr]]:
    if starred(node.args):
        raise error_at(node, Code.INVALID_ARGUMENTS, "a logger call takes its arguments written out")
    if attr == "log" and len(node.args) > 1:
        return node.args[0], node.args[1:]
    if attr == "log" or not node.args:
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{attr}` takes a message")
    return constants_at([LOG_LEVELS[attr]], node)[0], node.args


def given_values(text: str, values: list[ast.expr], node: ast.Call) -> ast.expr:
    keyed = len(values) == 1 and "%(" in text
    return values[0] if keyed else placed(ast.Tuple(values, ast.Load()), node)


def message_text(site: Site, node: ast.Call, rest: list[ast.expr]) -> ast.expr:
    message, *values = rest
    text = string_literal(message)
    if not values:
        shown = placed(ast.FormattedValue(message, -1, None), message)
        return message if text is not None else placed(ast.JoinedStr([shown]), message)
    if text is None:
        raise error_at(message, Code.INVALID_FORMAT, "a log message with arguments is a text written out")
    numbers: set[ast.FormattedValue] = set()
    formatted = placed(ast.BinOp(message, ast.Mod(), given_values(text, values, node)), node)
    made = printf(formatted, text, set(), numbers)
    for field in numbers:
        if site.base_type(field.value) == FLOAT:
            wrap_field(field, called("int", [field.value], field.value))
    for part in made.values:
        if isinstance(part, ast.FormattedValue):
            written_repr(part)
    return made


def checked_call(attr: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        assert isinstance(e.func, ast.Attribute)
        check_keywords(e, attr)
        level, rest = level_and_rest(e, attr)
        return site.call_instead(e, RECORD, [e.func.value, level, message_text(site, e, rest)], [])

    return check
