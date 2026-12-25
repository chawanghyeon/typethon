import ast
from collections.abc import Collection

from typethon.middle.library import Forms
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import called

UTILS = "email.utils"
FROM_TEXT = "parsedate_to_datetime"
NO_DATE = "$native_email_no_datetime"
MAKERS = {
    "EmailMessage": "new_message",
    "MIMEText": "new_text",
    "MIMEBase": "new_base",
    "MIMEMultipart": "new_multipart",
    "MIMEApplication": "new_application",
}
LEFT_OUT = {
    "policy": "typethon writes a message with the default policy of its class; leave out `policy=`",
    "_subparts": "call `attach` for each part; leave out `_subparts=`",
    "_encoder": "typethon encodes the bytes as base64; leave out `_encoder=`",
}


class MadeForms(Forms):
    made: Collection[str] = ()

    def start(self, tree: ast.Module) -> None:
        for base in (b for stmt in tree.body if isinstance(stmt, ast.ClassDef) for b in stmt.bases):
            key = self.program.target(base)
            if key is not None and key[1] in self.made:
                self.program.refused(base, f"`{key[1]}` cannot be extended; write a function that takes one")


class EmailForms(MadeForms):
    made = (*MAKERS, "Message")

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        for keyword in node.keywords if name in self.made else ():
            if keyword.arg in LEFT_OUT:
                return self.program.refused(keyword.value, LEFT_OUT[keyword.arg])
        if name != FROM_TEXT:
            return None
        self.program.visit_given(node)
        node.func = self.program.definition(node.func, (UTILS, FROM_TEXT))
        node.keywords.append(placed(ast.keyword("like", called(NO_DATE, [], node)), node))
        return node
