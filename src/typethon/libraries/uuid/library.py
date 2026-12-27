import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Header, Library, Site, one_argument
from typethon.middle.types import INT, STR, JsonRules, Mode, OpaqueRules, PythonTwin, Step, Type, ValueT
from typethon.syntax.astutil import placed
from typethon.typeck.arguments import no_keywords

NAMESPACES = {"NAMESPACE_DNS": 0, "NAMESPACE_URL": 1, "NAMESPACE_OID": 2, "NAMESPACE_X500": 3}
SHOWN: dict[str, Step] = {"str": (STR, "tt_uuid_str({0})"), "repr": (STR, "tt_uuid_repr({0})")}
UUID = ValueT(
    "UUID",
    OpaqueRules(
        conversion=lambda name, others: SHOWN.get(name),
        attributes={"hex": (STR, "tt_uuid_hex({0})")},
        json=JsonRules("json/uuid_json.h"),
        twin=PythonTwin("uuid", "UUID", header="numbers/uuid_python.h"),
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
    unchanging=("UUID",),
    pure=("uuid.UUID",),
    functions={"UUID": make, "uuid4": uuid4, "uuid5": uuid5},
    type_headers={UUID: ("numbers/uuid.h",)},
    headers=(
        Header("numbers/uuid.h", unicode=frozenset(("int",))),
        Header("json/uuid_json.h", needs=("numbers/uuid.h", "json/validate.h"), late=True),
    ),
)
