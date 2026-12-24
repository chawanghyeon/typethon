import codecs
from functools import cache

from typethon.codegen.headers import CODECS
from typethon.middle.encoding_names import spellings
from typethon.middle.library import Header
from typethon.middle.program import Intrinsic
from typethon.mir.body import Call

CODEC_ORDER = ("utf-8", "ascii", "iso8859-1")
NAMED_CODECS = (Intrinsic.ENCODE_NAMED, Intrinsic.DECODE_NAMED, Intrinsic.OPEN_ENCODED)


def reads_text(name: str) -> bool:
    return bool(getattr(codecs.lookup(name), "_is_text_encoding", True))


@cache
def codec_table() -> str:
    aliases, modules = spellings()
    found = {key: name for key, name in (aliases | modules).items() if reads_text(name)}
    groups = [[key for key, name in found.items() if name == codec] for codec in CODEC_ORDER]
    groups.append([key for key, name in found.items() if name not in CODEC_ORDER])
    rows = ", ".join(f'" {" ".join(names)} "' for names in groups)
    return f"static const char *const tt_codec_names[{len(groups)}] = {{{rows}}};"


def named_codecs(calls: list[Call]) -> list[Header]:
    used = any(call.callee in NAMED_CODECS for call in calls)
    return [Header(CODECS, before=lambda number: [codec_table()])] if used else []
