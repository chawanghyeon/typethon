from _environ import environ

__all__ = [
    "Error", "LC_ALL", "LC_COLLATE", "LC_CTYPE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME", "atof",
    "atoi", "delocalize", "getencoding", "getpreferredencoding", "setlocale", "strcoll", "strxfrm",
]

__lacks__ = {
    "currency": "write `f\"{amount:,.2f}\"` with the sign of the currency",
    "format_string": "write an f-string, as `f\"{n:,.2f}\"`",
    "getdefaultlocale": "read `os.environ.get(\"LANG\")`",
    "getlocale": "keep the name that `locale.setlocale` returned",
    "localeconv": "typethon writes numbers the same way in every locale, as `f\"{n:,.2f}\"` does",
    "localize": "write `f\"{n:,}\"`",
    "nl_langinfo": "typethon writes days and months in English",
    "normalize": "write the whole name of the locale, as `de_DE.UTF-8`",
    "str": "write `f\"{x:.12g}\"`",
}

LC_ALL = 0
LC_COLLATE = 1
LC_CTYPE = 2
LC_MONETARY = 3
LC_NUMERIC = 4
LC_TIME = 5
LC_MESSAGES = 6
VARIABLES = [
    "LC_ALL", "LC_COLLATE", "LC_CTYPE", "LC_MONETARY", "LC_NUMERIC", "LC_TIME", "LC_MESSAGES",
]
PLAIN = ("C", "POSIX", "C.UTF-8")
CHOSEN: list[str] = ["C", "C", "C", "C", "C", "C", "C"]


class Error(Exception):
    pass


def setlocale(category: int, locale: str | None = None) -> str:
    global CHOSEN
    if category < 0 or category > LC_MESSAGES:
        raise Error("unsupported locale setting")
    if locale is None:
        return CHOSEN[category]
    if locale and locale not in PLAIN:
        raise Error("unsupported locale setting")
    found = locale or environ.get("LC_ALL", "") or environ.get(VARIABLES[category], "") or environ.get("LANG", "") or "C"
    for at in range(len(CHOSEN)):
        if category == LC_ALL or category == at:
            CHOSEN[at] = found
    return found


def getencoding() -> str:
    return "UTF-8"


def getpreferredencoding(do_setlocale: bool = True) -> str:
    return "UTF-8"


def atof(string: str) -> float:
    return float(string)


def atoi(string: str) -> int:
    return int(string)


def delocalize(string: str) -> str:
    return string


def strcoll(string1: str, string2: str, /) -> int:
    return int(string1 > string2) - int(string1 < string2)


def strxfrm(string: str, /) -> str:
    return string
