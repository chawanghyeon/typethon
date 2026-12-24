import html
from html.entities import html5

from typethon.middle.library import Library

SHARED = "html/definitions.py"
C1_CODES = range(0x80, 0xA0)
HOST = {
    "ENTITY_TABLE": "\x00".join(part for item in html5.items() for part in item),
    "C1_TEXTS": "".join(html.unescape(f"&#{code};") for code in C1_CODES),
}
HTML = Library("html", sources={"html": SHARED}, host=HOST, imported_from={"HTMLParser": "html.parser"})
HTML_PARSER = Library(
    "html.parser",
    sources={"html.parser": SHARED},
    host=HOST,
    imported_from={"escape": "html", "unescape": "html"},
)
