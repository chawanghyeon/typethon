import re
import sys
from functools import lru_cache

FUNCTION = re.compile(
    r"^static [^;{}=\n]*?(?<![\w$])([\w$]+)\([^;{}]*?\)(?: \w+)*(?:;$|[ \n]\{(?:.*\}$|\n(?:(?!\}).*\n)*\}$))",
    re.MULTILINE,
)
WORD = re.compile(r"[A-Za-z_$][\w$]*")
RUNS_UNCALLED = "constructor"


@lru_cache(maxsize=1 << 13)
def words(text: str) -> frozenset[str]:
    return frozenset(map(sys.intern, WORD.findall(text)))


def parted(code: str) -> list[tuple[str, str]]:
    parts, at = [], 0
    for found in FUNCTION.finditer(code):
        parts += [("", code[at : found.start()]), (found[1], found[0])]
        at = found.end()
    return [*parts, ("", code[at:])]


@lru_cache(maxsize=8)
def reached(code: str) -> str:
    parts = parted(code)
    texts: dict[str, list[str]] = {}
    for name, text in parts:
        texts.setdefault(name, []).append(text)
    seen, waiting = {""}, [*texts[""], *(text for _, text in parts if RUNS_UNCALLED in text)]
    while waiting:
        fresh = (words(waiting.pop()) & texts.keys()) - seen
        seen |= fresh
        waiting += [text for name in fresh for text in texts[name]]
    return "".join(text for name, text in parts if name in seen or RUNS_UNCALLED in text)
