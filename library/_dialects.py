from typing import NamedTuple

__all__ = [
    "QUOTE_ALL",
    "QUOTE_MINIMAL",
    "QUOTE_NONE",
    "QUOTE_NONNUMERIC",
    "Dialect",
    "Error",
    "excel",
    "excel_tab",
    "get_dialect",
    "list_dialects",
    "made_dialect",
    "register_dialect",
    "unix_dialect",
    "unregister_dialect",
]

QUOTE_MINIMAL = 0
QUOTE_ALL = 1
QUOTE_NONNUMERIC = 2
QUOTE_NONE = 3


class Error(Exception):
    pass


class Dialect(NamedTuple):
    delimiter: str
    doublequote: bool
    escapechar: str | None
    lineterminator: str
    quotechar: str | None
    quoting: int
    skipinitialspace: bool
    strict: bool


excel = Dialect(",", True, None, "\r\n", '"', QUOTE_MINIMAL, False, False)
excel_tab = Dialect("\t", True, None, "\r\n", '"', QUOTE_MINIMAL, False, False)
unix_dialect = Dialect(",", True, None, "\n", '"', QUOTE_ALL, False, False)
known: dict[str, Dialect] = {"excel": excel, "excel-tab": excel_tab, "unix": unix_dialect}


def get_dialect(name: str) -> Dialect:
    found = known.get(name)
    if found is None:
        raise Error("unknown dialect")
    return found


def list_dialects() -> list[str]:
    return list(known)


def unregister_dialect(name: str) -> None:
    global known
    if name not in known:
        raise Error("unknown dialect")
    del known[name]


def must_be_char(name: str, char: str, ends: str) -> None:
    if len(char) != 1:
        raise TypeError(f'"{name}" must be a unicode character, not a string of length {len(char)}')
    if char in "\r\n":
        raise ValueError(f"bad {name} value")
    if char in ends:
        raise ValueError(f"bad {name} or lineterminator value")


def must_differ(left: str, right: str, names: str) -> None:
    if left == right:
        raise ValueError(f"bad {names} value")


def checked(form: Dialect) -> Dialect:
    quote, escape = form.quotechar, form.escapechar
    if form.quoting < 0 or form.quoting > 3:
        raise TypeError('bad "quoting" value')
    if quote is None and form.quoting != QUOTE_NONE:
        raise TypeError("quotechar must be set if quoting enabled")
    must_be_char("delimiter", form.delimiter, form.lineterminator)
    for name, char in [("escapechar", escape), ("quotechar", quote)]:
        if char is not None:
            must_be_char(name, char, form.lineterminator)
            must_differ(form.delimiter, char, f"delimiter or {name}")
            if char == " " and form.skipinitialspace:
                raise ValueError(f"bad {name} value")
    if escape is not None and quote is not None:
        must_differ(escape, quote, "escapechar or quotechar")
    return form


def made_dialect(
    dialect: str | Dialect | None,
    delimiter: str | None,
    doublequote: bool | None,
    escapechar: str | None,
    lineterminator: str | None,
    quotechar: str | None,
    quoting: int | None,
    skipinitialspace: bool | None,
    strict: bool | None,
) -> Dialect:
    base = excel if dialect is None else get_dialect(dialect) if isinstance(dialect, str) else dialect
    return checked(
        Dialect(
            base.delimiter if delimiter is None else delimiter,
            base.doublequote if doublequote is None else doublequote,
            base.escapechar if escapechar is None else escapechar,
            base.lineterminator if lineterminator is None else lineterminator,
            base.quotechar if quotechar is None else quotechar,
            base.quoting if quoting is None else quoting,
            base.skipinitialspace if skipinitialspace is None else skipinitialspace,
            base.strict if strict is None else strict,
        )
    )


def register_dialect(
    name: str,
    dialect: str | Dialect | None = None,
    *,
    delimiter: str | None = None,
    doublequote: bool | None = None,
    escapechar: str | None = None,
    lineterminator: str | None = None,
    quotechar: str | None = None,
    quoting: int | None = None,
    skipinitialspace: bool | None = None,
    strict: bool | None = None,
) -> None:
    global known
    known[name] = made_dialect(
        dialect, delimiter, doublequote, escapechar, lineterminator, quotechar, quoting, skipinitialspace, strict
    )
