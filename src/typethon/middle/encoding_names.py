import ast
import codecs
import encodings
from encodings.aliases import aliases
from functools import cache
from pkgutil import iter_modules

from typethon.syntax.expressions import is_none, string_literal

CODEC_ORDER = ("utf-8", "ascii", "iso8859-1", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "cp1252")


def codec_named(name: str) -> str:
    try:
        return codecs.lookup(name).name
    except (LookupError, ValueError):
        return ""


@cache
def spellings() -> tuple[dict[str, str], dict[str, str]]:
    modules = {module.name for module in iter_modules(encodings.__path__)} - aliases.keys()
    named = ({key: name for key in sorted(keys) if (name := codec_named(key))} for keys in (aliases, modules))
    others, own = named
    return others, own


def names_utf8(node: ast.expr) -> bool:
    text = string_literal(node)
    return is_none(node) or (text is not None and codec_named(text) == CODEC_ORDER[0])
