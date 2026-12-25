import smtplib
from inspect import getsource

from typethon.libraries.email.forms import MadeForms
from typethon.libraries.email.library import HOST, SAME, defined_names
from typethon.libraries.filesystem.library import SOCKETS
from typethon.libraries.http.library import TLS
from typethon.libraries.ssl.library import LIBRARY as SSL
from typethon.middle.library import Header, Key, Library, Picked, Refusal, Variant, defined_in, internal_name
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, BYTES, COPY_RAISES, FLOAT, INT, NONE, STR, ClassRules

MODULE = "smtplib"
HEADER = "client/smtp.h"
SIGNATURES: Signatures = {
    "smtp_connect": ((STR, INT, FLOAT), INT),
    "smtp_line": ((INT, INT), BYTES),
    "smtp_write": ((INT, BYTES), NONE),
    "smtp_secure": ((INT, STR, BOOL, BOOL), STR),
    "smtp_close": ((INT,), NONE),
    "smtp_say": ((STR,), NONE),
}
CLIENT = internal_name(MODULE, "SMTP")
MAKERS = {"SMTP": "new_smtp", "SMTP_SSL": "new_smtp_ssl"}
SHARED: dict[str, Key] = {
    **SAME,
    **{name: (SSL.name, name) for name in defined_names(SSL.name)},
    "SMTP_SSL": (MODULE, "SMTP"),
}


class SmtpForms(MadeForms):
    made = MAKERS


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    natives=native_table(SIGNATURES, (HEADER,)),
    headers=(Header(HEADER, needs=(SOCKETS, TLS), late=True),),
    host={**HOST, "LOWER_COMMANDS": int('"from:%s' in getsource(smtplib))},
    same_as=SHARED,
    overloads={name: ((made, lambda call: True),) for name, made in MAKERS.items()},
    variants={
        f"{CLIENT}.sendmail": (Variant(f"{CLIENT}.sendmail__one", 1, "to_addrs", Picked.TEXT),),
        f"{CLIENT}.send_message": (Variant(f"{CLIENT}.send_message__one", 2, "to_addrs", Picked.TEXT),),
    },
    class_rules={CLIENT: ClassRules(uncopied=COPY_RAISES)},
    forms=SmtpForms,
    refused={
        f"{MODULE}.LMTP": Refusal("typethon has no `smtplib.LMTP`", "use `smtplib.SMTP`"),
        f"{MODULE}.LMTP_PORT": Refusal("typethon has no `smtplib.LMTP`", "use `smtplib.SMTP`"),
    },
)
