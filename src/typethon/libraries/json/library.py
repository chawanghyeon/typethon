import ast

from typethon.libraries.json.any_values import CONVERSIONS, dumps, loads
from typethon.libraries.json.calls import DEFAULT, VALUE, dumped, loaded, value_of, with_default
from typethon.libraries.json.codec import BYTES_JSON
from typethon.libraries.json.forms import ANY, CALLED, JSON_MEMBERS, lower_json
from typethon.libraries.json.support import DETAILS, JSON, MODELS, VALIDATE, support
from typethon.libraries.re.matcher import REGEX
from typethon.middle.library import Derived, Expansion, Header, Library, Phase, Stage
from typethon.middle.natives import Native
from typethon.middle.types import BOOL, INT, JSONV, STR, Type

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


def add_json(tree: ast.Module, expansion: Expansion) -> None:
    if lower_json(tree, expansion.errors, ANY in expansion.needs):
        expansion.called |= CALLED


LIBRARY = Library(
    "json",
    natives={
        f"json_{name}": (Native(params, ret, f"tt_web_{name}", (MODELS,)),) for name, (params, ret) in READS.items()
    },
    derived={
        **{name: Derived(emit, runs=True) for name, emit in CONVERSIONS.items()},
        "model_dumps": Derived(dumps, dumped, runs=True),
        "model_loads": Derived(loads, loaded, runs=True),
    },
    support=support,
    headers=(
        Header(JSON, late=True),
        Header(VALIDATE, needs=(JSON, REGEX), late=True),
        Header(MODELS, needs=(VALIDATE,), late=True),
        Header(DETAILS, needs=(MODELS,), late=True),
        Header(BYTES_JSON, needs=(MODELS,), late=True),
    ),
    type_headers={JSONV: (JSON,)},
    rewritten={"json": JSON_MEMBERS},
    functions={VALUE: value_of, DEFAULT: with_default},
    stages=(Stage(Phase.MODELS, add_json),),
)
