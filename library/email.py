__all__ = []

__lacks__ = {
    "message_from_string": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "message_from_bytes": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "message_from_file": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "message_from_binary_file": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "parser": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "iterators": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "feedparser": "typethon writes messages and does not read one from its text; read the parts of it you need",
    "policy": "a message is written with the default policy of its class; use `EmailMessage()` or the `email.mime` classes",
    "generator": "a message is written with the default policy of its class; use `EmailMessage()` or the `email.mime` classes",
    "contentmanager": "a message is written with the default policy of its class; use `EmailMessage()` or the `email.mime` classes",
    "charset": "write the name of the charset, as `\"utf-8\"`",
    "headerregistry": "write `formataddr((name, address))` of `email.utils`",
}
