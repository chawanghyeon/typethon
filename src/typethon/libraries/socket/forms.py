import ast

from typethon.middle.library import Expansion
from typethon.syntax.astutil import placed
from typethon.syntax.import_forms import reads_module, rewrites_module
from typethon.syntax.new_nodes import part_of
from typethon.syntax.walk import Transformer

MODULE = "socket"
BUILTINS = {"error": "OSError", "timeout": "TimeoutError"}
MEMBERS = {
    **dict.fromkeys(("AF_UNSPEC", "AF_UNIX", "AF_INET", "AF_INET6"), "AddressFamily"),
    **dict.fromkeys(("SOCK_STREAM", "SOCK_DGRAM", "SOCK_RAW"), "SocketKind"),
}
DEFAULTS = ("getdefaulttimeout", "setdefaulttimeout")
OUTSIDE = "an extension module does not share the default timeout of the Python program that imports it"
OUTSIDE_ADVICE = "give each connection its own, as `smtplib.SMTP(host, timeout=10)`"


class SocketNames(Transformer):
    def __init__(self, given: Expansion) -> None:
        self.given = given

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if not reads_module(node.value, MODULE):
            return node
        if node.attr in BUILTINS:
            return placed(ast.Name(BUILTINS[node.attr], node.ctx), node)
        if node.attr in MEMBERS:
            return part_of(part_of(node.value, MEMBERS[node.attr], node), node.attr, node)
        if node.attr in DEFAULTS and not self.given.executable:
            self.given.errors.unsupported(node, OUTSIDE, OUTSIDE_ADVICE)
        return node


def name_errors(tree: ast.Module, given: Expansion) -> None:
    rewrites_module(tree, MODULE, (*BUILTINS, *DEFAULTS, *MEMBERS), SocketNames(given), given.errors)
