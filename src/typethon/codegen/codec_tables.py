import codecs
from functools import cache

from typethon.codegen.headers import CODECS, CODED
from typethon.middle.encoding_names import CODEC_ORDER, spellings
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import Header
from typethon.mir.body import Call

NAMED_CODECS = (Intrinsic.ENCODE_NAMED, Intrinsic.DECODE_NAMED, Intrinsic.OPEN_ENCODED)
CODED_CALLS = (Intrinsic.ENCODE_CODED, Intrinsic.DECODE_CODED, Intrinsic.OPEN_CODED)


def reads_text(name: str) -> bool:
    return bool(getattr(codecs.lookup(name), "_is_text_encoding", True))


@cache
def codec_table() -> str:
    aliases, modules = spellings()
    found = aliases | modules
    groups = [[key for key, name in found.items() if name == codec] for codec in CODEC_ORDER]
    others = [key for key, name in found.items() if name not in CODEC_ORDER]
    groups += [[key for key in others if reads_text(found[key]) == wanted] for wanted in (True, False)]
    rows = ", ".join(f'" {" ".join(names)} "' for names in groups)
    return f"static const char *const tt_codec_names[{len(groups)}] = {{{rows}}};"


def named_codecs(calls: list[Call]) -> list[Header]:
    used = {call.callee for call in calls if isinstance(call.callee, Intrinsic)}
    named = [Header(CODECS, before=lambda number: [codec_table()])] if used & set(NAMED_CODECS) else []
    return [Header(CODED), *named] if used & {*NAMED_CODECS, *CODED_CALLS} else []
