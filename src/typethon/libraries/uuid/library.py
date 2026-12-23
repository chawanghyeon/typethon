import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Library, Site, one_argument
from typethon.middle.types import INT, STR, JsonRules, Mode, OpaqueRules, Step, Type, ValueT
from typethon.syntax.astutil import placed
from typethon.typeck.methods import no_keywords

NAMESPACES = {"NAMESPACE_DNS": 0, "NAMESPACE_URL": 1, "NAMESPACE_OID": 2, "NAMESPACE_X500": 3}
SHOWN: dict[str, Step] = {"str": (STR, "tt_uuid_str({0})"), "repr": (STR, "tt_uuid_repr({0})")}
ORDERS = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}


def order(op: str, left: Type, right: Type, a: str, b: str) -> str | None:
    if op in ORDERS:
        return f"tt_cmp_UUID(&({a}), &({b}), {ORDERS[op]})"
    equal = f"tt_eq_UUID(&({a}), &({b}))"
    return equal if op == "Eq" else f"(!{equal})"


UUID = ValueT(
    "UUID",
    OpaqueRules(
        order=order,
        conversion=lambda name, others: SHOWN.get(name),
        attributes={"hex": (STR, "tt_uuid_hex({0})")},
        json=JsonRules("json/uuid_json.h"),
    ),
)
MADE: dict[Type, str] = {STR: "tt_uuid_from_str({0}, {line})"}


def make(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    return one_argument(site, e, UUID, MADE, "a str")


def uuid4(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    site.args(e, [], "`uuid4`")
    site.template(e, "tt_uuid4({line})")
    return UUID


def uuid5(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    if len(e.args) != 2:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`uuid5` takes 2 argument(s), got {len(e.args)}")
    first = e.args[0]
    if isinstance(first, ast.Name) and first.id in NAMESPACES and not site.local(first.id):
        site.arguments[e] = [placed(ast.Constant(NAMESPACES[first.id]), first), e.args[1]]
        site.args(e, [(INT, Mode.READ), (STR, Mode.READ)], "`uuid5`")
        site.template(e, "tt_uuid5(tt_uuid_namespace({0}), {1})")
    else:
        site.args(e, [(UUID, Mode.READ), (STR, Mode.READ)], "`uuid5`")
        site.template(e, "tt_uuid5({0}, {1})")
    return UUID


LIBRARY = Library(
    name="uuid",
    names=frozenset(("UUID", "uuid4", "uuid5", *NAMESPACES)),
    types=(UUID,),
    functions={"UUID": make, "uuid4": uuid4, "uuid5": uuid5},
    headers={"numbers/uuid.h": ("tt_UUID",)},
)
