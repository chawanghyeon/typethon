import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.lowering.templates import printf
from typethon.middle.format_spec import wrap_field, written_repr
from typethon.middle.library import CallCheck, Site, internal_name
from typethon.middle.types import EXCEPTION, FLOAT, Type, present
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import starred
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.new_nodes import called, constants_at
from typethon.syntax.walk import copied

LOG_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40, "critical": 50, "fatal": 50, "exception": 40}
LOG_LEVELS |= {"warn": 30}
LEVELS = (*LOG_LEVELS, "log")
RECORD = internal_name("logging", "record_message")
PREPARED = internal_name("logging", "Logger__prepared")
WARNING = "write `warning`"
FIXED_FIELDS = "`extra` adds fields to one record, and every log record of typethon has the same fields"
IN_MESSAGE = 'write the value into the message, as `logger.info("%s changed=%s", name, changed)`'


def old_name(func: ast.Attribute) -> CompileError:
    owner, dot, _ = source_text(func).rpartition(".")
    message = "`warn` is the old name of `warning`, and CPython writes a `DeprecationWarning` where it is called"
    fix = Fix(WARNING, Applicability.UNSAFE, (replaced(func, f"{owner}.warning"),)) if dot else help_only(WARNING)
    return error_at(func, Code.UNRESOLVED_ATTRIBUTE, message, fix)


def tells_exception(site: Site, given: ast.expr) -> bool:
    if isinstance(given, ast.Constant):
        return given.value is None or type(given.value) is bool
    return isinstance(given, ast.Name | ast.Attribute) and present(site.base_type(given)) == EXCEPTION


def check_keywords(site: Site, node: ast.Call, attr: str) -> None:
    for kw in node.keywords:
        if kw.arg == "extra":
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, FIXED_FIELDS, help_only(IN_MESSAGE))
        if kw.arg != "exc_info" or not tells_exception(site, kw.value):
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
        shown = placed(ast.FormattedValue(message, ord("s"), None), message)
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


def after_arguments(logger: ast.expr, given: list[ast.expr]) -> list[ast.keyword]:
    ordered = zip(("level", "message", "template"), given, strict=False)
    return [placed(ast.keyword(name, value), value) for name, value in [*ordered, ("logger", logger)]]


def checked_call(attr: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        assert isinstance(e.func, ast.Attribute)
        if attr == "warn":
            raise old_name(e.func)
        check_keywords(site, e, attr)
        level, rest = level_and_rest(e, attr)
        template = [copied(rest[0])] if len(rest) > 1 else []
        given = [level, message_text(site, e, rest), *template]
        logger = e.func.value
        if isinstance(logger, ast.Call) and named(logger.func, (PREPARED,)):
            return site.call_instead(e, RECORD, [], after_arguments(logger, given))
        return site.call_instead(e, RECORD, [logger, *given], [])

    return check
