import ast

from typethon.libraries.json.any_values import CONVERSIONS, dumps, loads
from typethon.libraries.json.calls import DEFAULT, VALUE, dumped, loaded, value_of, with_default
from typethon.libraries.json.codec import BYTES_JSON
from typethon.libraries.json.forms import (
    ANY,
    CALLED,
    DECODE_ERROR,
    ERROR_ATTRIBUTES,
    JSON_MEMBERS,
    called_within,
    lower_json,
)
from typethon.libraries.json.names import JSON_TREE
from typethon.libraries.json.support import ANY as ANY_HEADER
from typethon.libraries.json.support import DETAILS, JSON, MODELS, TREE, VALIDATE, WRITE, support
from typethon.libraries.re.matcher import REGEX
from typethon.middle.library import Derived, Errors, Expansion, Header, Library, Phase, Picked, Stage, Variant
from typethon.middle.natives import Native
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, JSONV, NONE, STR, Type

TREE_OF: dict[str, tuple[tuple[Type, ...], Type, str]] = {
    "tree": ((STR,), JSON_TREE, "of"),
    "read": ((STR,), JSON_TREE, "loads"),
    "text": ((JSON_TREE,), STR, "text"),
    "plain": ((JSON_TREE,), STR, "plain"),
    "shown": ((JSON_TREE,), STR, "shown"),
    "tuple": ((JSON_TREE,), JSON_TREE, "tuple"),
    "errors": ((STR,), JSON_TREE, "errors"),
    "refuse": ((STR, STR, INT), NONE, "refuse"),
    "size": ((JSON_TREE,), INT, "size"),
    "truthy": ((JSON_TREE,), BOOL, "truthy"),
    "nested": ((JSON_TREE,), BOOL, "nested"),
    "opaque": ((JSON_TREE,), BOOL, "opaque"),
    "null": ((JSON_TREE,), BOOL, "null"),
    "kind": ((JSON_TREE,), STR, "kind"),
    "class": ((JSON_TREE,), STR, "class"),
    "is": ((JSON_TREE, STR), BOOL, "is"),
    "same": ((JSON_TREE,), JSON_TREE, "same"),
    "alike": ((JSON_TREE, JSON_TREE), BOOL, "alike"),
    "less": ((JSON_TREE, JSON_TREE), BOOL, "less"),
    "has": ((JSON_TREE, JSON_TREE), BOOL, "has"),
    "keyed": ((JSON_TREE, STR), BOOL, "keyed"),
    "item": ((JSON_TREE, JSON_TREE), JSON_TREE, "item"),
    "at": ((JSON_TREE, INT), JSON_TREE, "at"),
    "key": ((JSON_TREE, INT), STR, "key"),
    "name": ((JSON_TREE, INT), JSON_TREE, "name"),
    "value": ((JSON_TREE, INT), JSON_TREE, "value"),
    "find": ((JSON_TREE, STR), JSON_TREE, "find"),
    "get": ((JSON_TREE, STR, JSON_TREE), JSON_TREE, "get"),
    "joined": ((JSON_TREE, JSON_TREE, STR), JSON_TREE, "joined"),
    "set": ((JSON_TREE, JSON_TREE, JSON_TREE), NONE, "set"),
    "unset": ((JSON_TREE, JSON_TREE), NONE, "unset"),
    "update": ((JSON_TREE, JSON_TREE), NONE, "update"),
    "within": ((JSON_TREE, JSON_TREE), BOOL, "within"),
    "insert": ((JSON_TREE, INT, JSON_TREE), NONE, "insert"),
    "take": ((JSON_TREE, JSON_TREE), JSON_TREE, "take"),
    "place": ((JSON_TREE, JSON_TREE, JSON_TREE), NONE, "place"),
    "real": ((JSON_TREE,), FLOAT, "real"),
    "append": ((JSON_TREE, JSON_TREE), NONE, "append"),
    "dumps": ((JSON_TREE, INT, BOOL, BOOL), STR, "dumps"),
    "texts": ((JSON_TREE, BOOL), JSON_TREE, "texts"),
    "finite": ((JSON_TREE, BOOL, BOOL), NONE, "finite"),
}


def add_json(tree: ast.Module, expansion: Expansion) -> None:
    used = called_within(tree)
    if lower_json(tree, expansion.errors, ANY in expansion.needs, used):
        expansion.called |= CALLED | used | set(ERROR_ATTRIBUTES.values())


LIBRARY = Library(
    "json",
    pure=("json.dumps",),
    natives={
        **{f"json_{name}": (Native(taken, ret, f"tt_tree_{c}", (TREE,)),) for name, (taken, ret, c) in TREE_OF.items()},
    },
    hidden={"JsonTree": JSON_TREE},
    derived={
        **{name: Derived(emit, runs=True) for name, emit in CONVERSIONS.items()},
        "model_dumps": Derived(dumps, dumped, runs=True),
        "model_loads": Derived(loads, loaded, runs=True),
    },
    support=support,
    headers=(
        Header(ANY_HEADER),
        Header(JSON, needs=(ANY_HEADER,), late=True),
        Header(WRITE, needs=(JSON,), late=True),
        Header(VALIDATE, needs=(WRITE, REGEX), late=True),
        Header(MODELS, needs=(VALIDATE,), late=True),
        Header(TREE, needs=(MODELS,), late=True),
        Header(DETAILS, needs=(MODELS,), late=True),
        Header(BYTES_JSON, needs=(MODELS,), late=True),
    ),
    type_headers={JSONV: (WRITE,), JSON_TREE: (ANY_HEADER,)},
    variants={
        "$json_loads": (Variant("$json_loads_bytes", 0, "text", Picked.TYPE, (BYTES,)),),
        "$json_given_text": (Variant("$json_given_bytes", 0, "text", Picked.TYPE, (BYTES,)),),
    },
    errors=Errors(
        {DECODE_ERROR: ("ValueError",)},
        after="AttributeError",
        attributes=ERROR_ATTRIBUTES,
        homes={DECODE_ERROR: "json"},
    ),
    rewritten={"json": JSON_MEMBERS},
    fills={"$within_": "`{}`", "$any_": "`{}`"},
    functions={VALUE: value_of, DEFAULT: with_default},
    writes_json=(VALUE,),
    stages=(Stage(Phase.MODELS, add_json),),
    writes=("JsonDecoder", "JsonValue"),
)
