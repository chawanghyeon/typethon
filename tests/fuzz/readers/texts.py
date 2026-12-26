import ast
import base64
import binascii
import configparser
import csv
import html
import io
import ipaddress
import json
import re
import shlex
import sys
import time
import tomllib
import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import date, datetime
from datetime import time as clock
from decimal import Decimal
from fractions import Fraction
from typing import Any
from urllib.parse import parse_qsl, quote, unquote, unquote_plus, urljoin, urlsplit
from zoneinfo import ZoneInfo

from lines import given_lines, told
from pages import PAGES


def read_json(text: str) -> str:
    value: Any = json.loads(text)
    return json.dumps(value)


def read_literal(text: str) -> str:
    value: Any = ast.literal_eval(text)
    return repr(value)


def read_toml(text: str) -> str:
    return repr(tomllib.loads(text))


def read_date(text: str) -> str:
    return repr(date.fromisoformat(text))


def read_clock(text: str) -> str:
    return repr(clock.fromisoformat(text))


def read_datetime(text: str) -> str:
    return repr(datetime.fromisoformat(text))


def read_format(text: str) -> str:
    template, _, given = text.partition("|")
    return repr(time.strptime(given, template))


def read_decimal(text: str) -> str:
    return repr(Decimal(text))


def read_fraction(text: str) -> str:
    return repr(Fraction(text))


def read_int(text: str) -> str:
    return repr(int(text))


def read_int_of_any_base(text: str) -> str:
    return repr(int(text, 0))


def read_float(text: str) -> str:
    return repr(float(text))


def read_uuid(text: str) -> str:
    return repr(uuid.UUID(text))


def read_base64(text: str) -> str:
    return repr(base64.b64decode(text))


def read_strict_base64(text: str) -> str:
    return repr(base64.b64decode(text, validate=True))


def read_hex(text: str) -> str:
    return repr(bytes.fromhex(text))


def read_unhexlify(text: str) -> str:
    return repr(binascii.unhexlify(text))


def read_url(text: str) -> str:
    parts = urlsplit(text)
    return repr((parts.scheme, parts.netloc, parts.path, parts.query, parts.fragment, parts.hostname, parts.port))


def read_joined_url(text: str) -> str:
    base, _, path = text.partition("|")
    return repr(urljoin(base, path))


def read_query(text: str) -> str:
    return repr(parse_qsl(text, keep_blank_values=True))


def read_quoted(text: str) -> str:
    return repr((unquote(text), unquote_plus(text), quote(text)))


def read_address(text: str) -> str:
    return repr(ipaddress.IPv4Address(text))


def read_long_address(text: str) -> str:
    return repr(ipaddress.IPv6Address(text))


def read_network(text: str) -> str:
    return repr(ipaddress.IPv4Network(text))


def read_shell(text: str) -> str:
    return repr(shlex.split(text))


def read_rows(text: str) -> str:
    return repr(list(csv.reader(io.StringIO(text))))


def read_options(text: str) -> str:
    parser = configparser.ConfigParser()
    parser.read_string(text)
    return repr([(name, parser.items(name)) for name in parser.sections()])


def read_entities(text: str) -> str:
    return repr(html.unescape(text))


def read_tree(text: str) -> str:
    return repr(ET.tostring(ET.fromstring(text), encoding="unicode"))


def read_zone(text: str) -> str:
    return repr(datetime(2024, 7, 1, tzinfo=ZoneInfo(text)).utcoffset())


def read_pattern(text: str) -> str:
    pattern, _, given = text.partition("|")
    found = re.compile(pattern).search(given[:12])
    return repr(None if found is None else (found.span(), found.groups()))


READERS: dict[str, Callable[[str], str]] = {
    "json": read_json,
    "literal": read_literal,
    "toml": read_toml,
    "date": read_date,
    "clock": read_clock,
    "datetime": read_datetime,
    "format": read_format,
    "decimal": read_decimal,
    "fraction": read_fraction,
    "int": read_int,
    "int_of_any_base": read_int_of_any_base,
    "float": read_float,
    "uuid": read_uuid,
    "base64": read_base64,
    "strict_base64": read_strict_base64,
    "hex": read_hex,
    "unhexlify": read_unhexlify,
    "url": read_url,
    "joined_url": read_joined_url,
    "query": read_query,
    "quoted": read_quoted,
    "address": read_address,
    "long_address": read_long_address,
    "network": read_network,
    "shell": read_shell,
    "rows": read_rows,
    "options": read_options,
    "entities": read_entities,
    "tree": read_tree,
    "zone": read_zone,
    "pattern": read_pattern,
}


def main() -> None:
    for kind, data in given_lines(sys.argv[1]):
        told(kind, READERS[kind] if kind in READERS else PAGES[kind], data.decode())


if __name__ == "__main__":
    main()
