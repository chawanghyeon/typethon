import ast
import unicodedata
from collections.abc import Callable

from typethon.libraries.unicodedata.tables import SYLLABLE, names, normal_forms, numbers, properties
from typethon.middle.library import Forms, Header, Library, defined_in
from typethon.middle.natives import Natives, native_table
from typethon.middle.types import BOOL, FLOAT, INT, STR
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_none, string_literal

MODULE = "unicodedata"
PROPERTIES, NUMBERS = "text/ucd_properties.h", "text/ucd_numbers.h"
NAMES, NORMAL_FORMS = "text/ucd_names.h", "text/ucd_normal.h"
FIRST_SYLLABLE, SILENT_LEAD = 0xAC00, 11
LEADS, VOWELS, TAILS = 19, 21, 28
SAMPLE = "abcdefg"
NATIVES: Natives = {
    **native_table(
        {
            "ucd_category": ((INT,), STR),
            "ucd_bidirectional": ((INT,), STR),
            "ucd_width": ((INT,), STR),
            "ucd_combining": ((INT,), INT),
            "ucd_mirrored": ((INT,), INT),
        },
        (PROPERTIES,),
    ),
    **native_table(
        {
            "ucd_decimal": ((INT,), INT),
            "ucd_digit": ((INT,), INT),
            "ucd_numeric": ((INT,), FLOAT),
        },
        (NUMBERS,),
    ),
    **native_table({"ucd_name": ((INT,), STR), "ucd_lookup": ((STR,), INT)}, (NAMES,)),
    **native_table({"ucd_normalize": ((STR, BOOL, BOOL), STR)}, (NORMAL_FORMS,)),
}


def refusal(function: Callable[..., object], name: str) -> str:
    try:
        function(SAMPLE)
    except TypeError as error:
        return str(error).replace(name, "@").replace(str(len(SAMPLE)), "#")
    raise AssertionError(f"`unicodedata.{name}` takes a text of {len(SAMPLE)} characters")


def syllable_part(code: int) -> str:
    return unicodedata.name(chr(FIRST_SYLLABLE + code)).removeprefix(SYLLABLE)


def syllable_parts() -> dict[str, int | str]:
    vowel = syllable_part(SILENT_LEAD * VOWELS * TAILS)
    alone = syllable_part(0)
    return {
        "LEADS": " ".join(syllable_part(i * VOWELS * TAILS).removesuffix(vowel) for i in range(LEADS)),
        "VOWELS": " ".join(syllable_part((SILENT_LEAD * VOWELS + i) * TAILS) for i in range(VOWELS)),
        "TAILS": " ".join(syllable_part(i).removeprefix(alone) for i in range(TAILS)),
    }


def found_by(name: str) -> str | None:
    try:
        return unicodedata.lookup(name)
    except KeyError:
        return None


def with_default(call: ast.Call) -> bool:
    return len(call.args) == 2


def with_none(call: ast.Call) -> bool:
    fits = with_default(call) and is_none(call.args[1])
    if fits:
        call.args = call.args[:1]
    return fits


class UnicodedataForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        written = string_literal(node.args[0]) if name == "lookup" and len(node.args) == 1 else None
        found = None if written is None else found_by(written)
        return None if found is None else placed(ast.Constant(found), node)


LIBRARY = Library(
    MODULE,
    natives=NATIVES,
    headers=(
        Header(PROPERTIES, before=lambda number: properties()),
        Header(NUMBERS, before=lambda number: numbers()),
        Header(NAMES, before=lambda number: names()),
        Header(NORMAL_FORMS, needs=(PROPERTIES,), before=lambda number: normal_forms()),
    ),
    sources=defined_in(MODULE),
    host={
        "unidata_version": unicodedata.unidata_version,
        "ONLY_ARGUMENT": refusal(unicodedata.category, "category"),
        "FIRST_ARGUMENT": refusal(unicodedata.name, "name"),
        "EXACT_NUMBERED": int(found_by("cjk unified ideograph-4e00") is None),
        "EXACT_SYLLABLES": int(found_by("hangul syllable ga") is None),
        **syllable_parts(),
    },
    overloads={
        name: ((f"{name}_or_none", with_none), (f"{name}_or", with_default))
        for name in ("name", "decimal", "digit", "numeric")
    },
    forms=UnicodedataForms,
)
