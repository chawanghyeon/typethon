import locale

from typethon.libraries.filesystem.library import FILES
from typethon.libraries.locale.forms import MODULE, check_locale
from typethon.middle.library import Header, Library, Phase, Refusal, Stage, defined_in
from typethon.middle.limits import AS_INT, AS_SYSTEM
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import STR

HEADER = "system/locale.h"
CATEGORIES = ("LC_ALL", "LC_COLLATE", "LC_CTYPE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME")
CALLS: Signatures = {
    "fs_locale_set": ((AS_INT, AS_SYSTEM), STR),
    "fs_locale_codeset": ((), STR),
}
NUMBERS = 'typethon writes numbers the same way in every locale; write the separators as `f"{n:,.2f}"` does'
READING = 'typethon reads numbers the same way in every locale; write `float(text.replace(",", ""))`'
ORDER = "typethon orders texts by their characters in every locale; sort by a key such as `str.casefold`"
NAMES = 'typethon keeps no locale to read back; read `os.environ.get("LANG")`'
REASONS = {
    **dict.fromkeys(("format_string", "currency", "localeconv", "localize", "str"), NUMBERS),
    **dict.fromkeys(("atof", "atoi", "delocalize"), READING),
    **dict.fromkeys(("strcoll", "strxfrm"), ORDER),
    **dict.fromkeys(("getlocale", "getdefaultlocale", "normalize", "nl_langinfo"), NAMES),
    "getencoding": "write `locale.getpreferredencoding()`, which also knows that Python reads UTF-8 in the C locale",
}


LIBRARY = Library(
    MODULE,
    native_table(CALLS, (HEADER,)),
    sources=defined_in(MODULE),
    host={name: vars(locale)[name] for name in CATEGORIES},
    refused={f"{MODULE}.{name}": Refusal(f"typethon has no `{MODULE}.{name}`", why) for name, why in REASONS.items()},
    headers=(Header(HEADER, needs=(FILES,)),),
    stages=(Stage(Phase.DECORATED, check_locale),),
)
