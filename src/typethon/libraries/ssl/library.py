import ast

from typethon.libraries.socket.library import LIBRARY as SOCKET
from typethon.libraries.socket.library import WAITS
from typethon.middle.library import Forms, Library, Refusal, defined_in, internal_name, shared_from
from typethon.middle.types import COPY_RAISES, ClassRules

MODULE = "ssl"
CONTEXT = "SSLContext"
SSL_CONTEXT = internal_name(MODULE, CONTEXT)
WRAPPED = "context.wrap_socket(sock, server_hostname=host)"
UNVERIFIED, MADE = "_create_unverified_context", "unverified_context"
DEFAULT = "write `ssl.create_default_context()`"
VERSIONS = Refusal("typethon connects with TLS 1.2 or later", DEFAULT)
UNCHECKED = Refusal(
    "typethon has no hidden context of `ssl`",
    "write `context = ssl.create_default_context()`, `context.check_hostname = False` and "
    "`context.verify_mode = ssl.CERT_NONE`, which takes the check of the server away",
)
EVERY_REQUEST = Refusal(
    "typethon has no switch that takes the check of the server away from every request",
    "give a context to each request that needs one, as `urlopen(url, context=ssl._create_unverified_context())`",
)


class SslForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        given = bool(node.args or node.keywords)
        if name == CONTEXT:
            return self.program.refused(node, f"a context of typethon starts with the checks on; {DEFAULT}")
        if name in ("create_default_context", UNVERIFIED) and given:
            return self.program.refused(node, f"typethon trusts the certificates of the system; {DEFAULT}")
        if name == UNVERIFIED:
            node.func = self.program.definition(node.func, (MODULE, MADE))
            return node
        return None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host=SOCKET.host,
    same_as=shared_from(SOCKET.name),
    forms=SslForms,
    class_rules={SSL_CONTEXT: ClassRules(uncopied=COPY_RAISES)},
    only_as={UNVERIFIED: f"as a call such as `ssl.{UNVERIFIED}()`"},
    refused={
        f"{MODULE}._create_stdlib_context": UNCHECKED,
        f"{MODULE}._create_default_https_context": EVERY_REQUEST,
        **{f"{MODULE}.{name}": VERSIONS for name in ("PROTOCOL_TLS", "PROTOCOL_TLS_CLIENT", "TLSVersion")},
        f"{MODULE}.PROTOCOL_TLS_SERVER": Refusal("typethon has no TLS server", "put the server behind a proxy"),
        f"{MODULE}.wrap_socket": Refusal(
            "`ssl.wrap_socket` checks nothing about the server, and Python 3.12 took it away",
            f"write `{WRAPPED}`",
        ),
        f"{MODULE}.SSLSocket": Refusal(
            f"a socket that `{WRAPPED}` gives is a `socket.socket` in typethon", "write `socket.socket`"
        ),
    },
    blocking={f"{SSL_CONTEXT}.wrap_socket": WAITS},
)
