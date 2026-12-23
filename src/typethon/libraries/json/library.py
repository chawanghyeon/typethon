from typethon.libraries.json.calls import DEFAULT, VALUE, value_of, with_default
from typethon.middle.library import Library
from typethon.middle.natives import Native
from typethon.middle.types import BOOL, INT, STR, Type

READS: dict[str, tuple[tuple[Type, ...], Type]] = {
    "plain": ((STR,), STR),
    "size": ((STR,), INT),
    "item": ((STR, STR), STR),
    "has": ((STR, STR), BOOL),
    "get": ((STR, STR, STR), STR),
    "key": ((STR, INT), STR),
    "value": ((STR, INT), STR),
    "alike": ((STR, STR), BOOL),
    "less": ((STR, STR), BOOL),
    "truthy": ((STR,), BOOL),
    "repr": ((STR,), STR),
    "tupled": ((STR, INT), STR),
    "joined": ((STR, STR, STR), STR),
    "edit": ((STR, STR, STR, INT), STR),
    "dumps": ((STR, INT, BOOL, BOOL), STR),
    "loads": ((STR,), STR),
}

LIBRARY = Library(
    "json",
    natives={f"json_{name}": (Native(params, ret, f"tt_web_{name}"),) for name, (params, ret) in READS.items()},
    functions={VALUE: value_of, DEFAULT: with_default},
)
