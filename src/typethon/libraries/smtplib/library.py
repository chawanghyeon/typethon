import smtplib
from inspect import getsource

from typethon.libraries.email.forms import MadeForms
from typethon.libraries.email.library import HOST, SAME
from typethon.libraries.ssl.library import LIBRARY as SSL
from typethon.middle.library import Key, Library, Picked, Refusal, Variant, defined_in, internal_name, shared_from
from typethon.middle.types import COPY_RAISES, ClassRules

MODULE = "smtplib"
CLIENT = internal_name(MODULE, "SMTP")
MAKERS = {"SMTP": "new_smtp", "SMTP_SSL": "new_smtp_ssl"}
SHARED: dict[str, Key] = {**SAME, **shared_from(SSL.name), "SMTP_SSL": (MODULE, "SMTP")}


class SmtpForms(MadeForms):
    made = MAKERS


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={**HOST, "LOWER_COMMANDS": int('"from:%s' in getsource(smtplib))},
    same_as=SHARED,
    overloads={name: ((made, lambda call: True),) for name, made in MAKERS.items()},
    variants={
        f"{CLIENT}.sendmail": (Variant(f"{CLIENT}.$sendmail__one", 1, "to_addrs", Picked.TEXT),),
        f"{CLIENT}.send_message": (Variant(f"{CLIENT}.$send_message__one", 2, "to_addrs", Picked.TEXT),),
    },
    class_rules={CLIENT: ClassRules(uncopied=COPY_RAISES)},
    forms=SmtpForms,
    refused={
        f"{MODULE}.LMTP": Refusal("typethon has no `smtplib.LMTP`", "use `smtplib.SMTP`"),
        f"{MODULE}.LMTP_PORT": Refusal("typethon has no `smtplib.LMTP`", "use `smtplib.SMTP`"),
    },
)
