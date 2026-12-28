import ast
from http import HTTPStatus

from typethon.libraries.socket.library import LIBRARY as SOCKET
from typethon.libraries.ssl.library import LIBRARY as SSL
from typethon.middle.library import Library, Phase, Picked, Stage, Variant, internal_name, shared_from
from typethon.middle.types import COPY_RAISES, INT, ClassRules
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import classes_named, instance_test
from typethon.syntax.import_forms import imported_path
from typethon.syntax.imports import imports_in, loads_from
from typethon.syntax.new_nodes import loaded
from typethon.syntax.statements import caught_classes
from typethon.syntax.walk import Transformer, copied

DEFINITIONS = "http/definitions.py"
STATUS, CLIENT = "http", "http.client"
CLIENT_NAMES = (
    "BadStatusLine",
    "CannotSendRequest",
    "HTTPException",
    "HTTPMessage",
    "HTTPResponse",
    "ImproperConnectionState",
    "InvalidURL",
    "NotConnected",
    "RemoteDisconnected",
    "ResponseNotReady",
    "UnknownProtocol",
    "responses",
)
MESSAGE, ANSWER = internal_name(CLIENT, "HTTPMessage"), internal_name(CLIENT, "HTTPResponse")
CONNECTIONS = tuple(internal_name(CLIENT, name) for name in ("HTTPConnection", "HTTPSConnection"))
BASES = {f"{CLIENT}.{name}" for name in ("BadStatusLine", "HTTPException")}
GONE = "RemoteDisconnected"
HIDDEN = f"ttw__{GONE}"
HOST = {"TEXTS": "\n".join(f"{s.value}\t{s.phrase}\t{s.description}" for s in HTTPStatus)}


class Disconnections(Transformer):
    def __init__(self, tree: ast.Module) -> None:
        self.imported = {i.path: i.qualified for i in imports_in(tree)}
        self.source = next((s for s in tree.body if loads_from(s, (CLIENT,))), None)

    def missed(self, caught: ast.expr) -> ast.expr:
        if isinstance(caught, ast.Attribute):
            return placed(ast.Attribute(copied(caught.value), GONE, ast.Load()), caught)
        if self.source is not None and all(a.asname != HIDDEN for a in self.source.names):
            self.source.names.append(placed(ast.alias(GONE, HIDDEN), self.source))
        return loaded(HIDDEN, caught)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        test = instance_test(node)
        kinds = [] if test is None else classes_named(test[1])
        wide = next((k for k in kinds if imported_path(k, self.imported) in BASES), None)
        if wide is None:
            return node
        other = placed(ast.Call(copied(node.func), [copied(node.args[0]), self.missed(wide)], []), node)
        return placed(ast.BoolOp(ast.Or(), [node, other]), node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        kinds = caught_classes(node)
        wide = next((k for k in kinds if imported_path(k, self.imported) in BASES), None)
        if wide is not None and f"{CLIENT}.{GONE}" not in [imported_path(k, self.imported) for k in kinds]:
            node.type = placed(ast.Tuple([*kinds, self.missed(wide)], ast.Load()), wide)
        return node


HTTP = Library(STATUS, sources={STATUS: DEFINITIONS}, host=HOST, imported_from=dict.fromkeys(CLIENT_NAMES, CLIENT))
HTTP_CLIENT = Library(
    CLIENT,
    sources={CLIENT: "http/connections/definitions.py"},
    host={**HOST, **SOCKET.host},
    same_as=shared_from(SOCKET.name, SSL.name),
    imported_from={"HTTPStatus": STATUS},
    stages=(Stage(Phase.DECORATED, lambda tree, given: Disconnections(tree).visit(tree)),),
    class_rules={
        **dict.fromkeys(CONNECTIONS, ClassRules(uncopied=COPY_RAISES)),
        MESSAGE: ClassRules(handle=True, listed="$listed"),
        ANSWER: ClassRules(handle=True, uncopied=COPY_RAISES),
    },
    variants={
        f"{MESSAGE}.get": (
            Variant(f"{MESSAGE}.$get__text", 1, "failobj", Picked.TEXT),
            Variant(f"{MESSAGE}.$get__number", 1, "failobj", Picked.TYPE, (INT,)),
        ),
        f"{MESSAGE}.get_all": (Variant(f"{MESSAGE}.$get_all__list", 1, "failobj"),),
        f"{MESSAGE}.get_content_charset": (
            Variant(f"{MESSAGE}.$get_content_charset__text", 0, "failobj", Picked.TEXT),
        ),
        f"{ANSWER}.getheader": (Variant(f"{ANSWER}.$getheader__text", 1, "default", Picked.TEXT),),
    },
)
