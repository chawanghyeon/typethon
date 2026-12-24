import codecs
import encodings
from encodings.aliases import aliases
from functools import cache
from pkgutil import iter_modules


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
