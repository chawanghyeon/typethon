import ast

from typethon.middle.library import Forms, Library, Refusal, defined_in

MODULE = "ssl"
CONTEXT = "SSLContext"
DEFAULT = "write `ssl.create_default_context()`"
VERSIONS = Refusal("typethon connects with TLS 1.2 or later", DEFAULT)
UNCHECKED = Refusal(
    "typethon has no hidden context of `ssl`",
    "write `context = ssl.create_default_context()`, `context.check_hostname = False` and "
    "`context.verify_mode = ssl.CERT_NONE`, which takes the check of the server away",
)


class SslForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == CONTEXT:
            return self.program.refused(node, f"a context of typethon starts with the checks on; {DEFAULT}")
        if name == "create_default_context" and (node.args or node.keywords):
            return self.program.refused(node, f"typethon trusts the certificates of the system; {DEFAULT}")
        return None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    forms=SslForms,
    refused={
        **{f"{MODULE}.{name}": UNCHECKED for name in ("_create_stdlib_context", "_create_unverified_context")},
        **{f"{MODULE}.{name}": VERSIONS for name in ("PROTOCOL_TLS", "PROTOCOL_TLS_CLIENT", "TLSVersion")},
        f"{MODULE}.PROTOCOL_TLS_SERVER": Refusal("typethon has no TLS server", "put the server behind a proxy"),
        f"{MODULE}.wrap_socket": Refusal("typethon has no sockets of its own", "use `httpx`, `requests` or `smtplib`"),
    },
)
