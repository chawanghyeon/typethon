import re
from dataclasses import replace

from typethon.libraries.entries import arg, entries, entry
from typethon.libraries.logging.loggers import GET_LOGGER, ROOT_CALLS, Loggers, logger_name
from typethon.middle.library import Handle, Library, Refusal
from typethon.middle.types import BOOL, INT, NONE, STR, Type

LOG_FORMAT = "%(levelname)s:%(name)s:%(message)s"
LEVEL_NAMES = {
    "NOTSET": 0,
    "DEBUG": 10,
    "INFO": 20,
    "WARNING": 30,
    "WARN": 30,
    "ERROR": 40,
    "CRITICAL": 50,
    "FATAL": 50,
}
LOG_FIELD = re.compile(r"%(?:%|\((?P<name>\w+)\)(?P<flags>-?\d*)(?P<kind>[sd]))")
LOG_FIELDS = {
    "asctime": "s",
    "levelname": "s",
    "levelno": "sd",
    "name": "s",
    "message": "s",
    "process": "sd",
    "processName": "s",
    "threadName": "s",
}


def format_error(text: str) -> str | None:
    if "%" in LOG_FIELD.sub("", text):
        return "a log format holds only `%(name)s` fields and `%%`"
    for m in LOG_FIELD.finditer(text):
        if m["name"] and m["kind"] not in LOG_FIELDS.get(m["name"], ""):
            return f"`%({m['name']}){m['kind']}` is not a field of a log record typethon supports"
        if m["name"] and m["flags"].lstrip("-").startswith("0"):
            return "a log format pads with spaces, as `%(name)-8s` or `%(name)8s`"
    return None


BASIC: dict[Type, str] = {
    INT: "tt_log_basic({0}, {1}, {2})",
    STR: "tt_log_basic_text({0}, {1}, {2}, {line})",
}
LEVEL: dict[Type, str] = {
    INT: "tt_log_set_level({0}, {1})",
    STR: "tt_log_set_level({0}, tt_log_level_text({1}, {line}))",
}
FORMAT = arg("format", STR, default=repr(LOG_FORMAT), literal=True, valid=format_error)
TABLE = {
    "logging.basicConfig": entry(
        NONE,
        BASIC,
        arg("level", INT, STR, default="-1"),
        FORMAT,
        arg("$stdout", BOOL, default="False", literal=True),
    ),
    "logging.$log": entry(
        NONE,
        "tt_log_emit({0}, {1}, {2}, {3})",
        arg("name", STR, literal=True),
        arg("level", INT),
        arg("msg", STR),
        arg("root", BOOL, literal=True),
        label="a log call",
    ),
    "logging.$level": replace(
        entry(NONE, LEVEL, arg("name", STR, literal=True), arg("level", INT, STR), label="`setLevel`"), pick=1
    ),
    "logging.$enabled": entry(
        BOOL, "tt_log_enabled({0}, {1})", arg("name", STR, literal=True), arg("level", INT), label="`isEnabledFor`"
    ),
}
LIBRARY = Library(
    name="logging",
    module=True,
    derived=entries(TABLE),
    constants={f"logging.{name}": level for name, level in LEVEL_NAMES.items()},
    lower=lambda given: Loggers(given).lower,
    rewritten={"logging": ROOT_CALLS},
    handles={GET_LOGGER: Handle("logger", "logging.Logger", logger_name)},
    refused={
        GET_LOGGER: Refusal(
            "a logger is used as `logging.getLogger(name).info(...)`, or kept in a module-level "
            "`logger = logging.getLogger(__name__)`"
        ),
    },
)
