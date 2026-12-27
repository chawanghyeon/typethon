import ast

from typethon.middle.library import CallCheck, Header, Library, Phase, Site, Stage, one_argument
from typethon.middle.types import STR, JsonRules, Mode, OpaqueRules, PythonTwin, Step, Type, ValueT
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import written_call
from typethon.syntax.scopes import Shadowing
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
    site.args(e, [(UUID, Mode.READ), (STR, Mode.READ)], "`uuid5`")
    site.template(e, "tt_uuid5({0}, {1})")
    return UUID


def namespace(which: int) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.template(e, f"tt_uuid_namespace({which})")
        return UUID

    return check


class Namespaces(Shadowing):
    def __init__(self, names: set[str]) -> None:
        super().__init__()
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.expr:
        read = isinstance(node.ctx, ast.Load) and self.visible(node, self.names) is not None
        return written_call(node.id, [], node) if read else node


def read_namespaces(tree: ast.Module) -> None:
    names = {i.name for i in imports_in(tree) if i.module == "uuid" and i.name in NAMESPACES}
    if names:
        Namespaces(names).visit(tree)


LIBRARY = Library(
    name="uuid",
    names=frozenset(("UUID", "uuid4", "uuid5", *NAMESPACES)),
    types=(UUID,),
    unchanging=("UUID",),
    pure=("uuid.UUID",),
    functions={
        "UUID": make,
        "uuid4": uuid4,
        "uuid5": uuid5,
        **{name: namespace(which) for name, which in NAMESPACES.items()},
    },
    stages=(Stage(Phase.NAMED, lambda tree, given: read_namespaces(tree)),),
    type_headers={UUID: ("numbers/uuid.h",)},
    headers=(
        Header("numbers/uuid.h", unicode=frozenset(("int",))),
        Header("json/uuid_json.h", needs=("numbers/uuid.h", "json/validate.h"), late=True),
    ),
)
