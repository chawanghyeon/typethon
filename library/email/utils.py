from _mail_addresses import (
    format_datetime,
    formataddr,
    getaddresses,
    make_msgid,
    mktime_tz,
    parseaddr,
    parsedate,
    parsedate_to_datetime,
    parsedate_tz,
    quote,
    unquote,
)
from _maildates import formatdate

__all__ = [
    "format_datetime",
    "formataddr",
    "formatdate",
    "getaddresses",
    "make_msgid",
    "mktime_tz",
    "parseaddr",
    "parsedate",
    "parsedate_to_datetime",
    "parsedate_tz",
    "quote",
    "unquote",
]

__lacks__ = {
    "localtime": "write `datetime.now().astimezone()` of `datetime`",
}
