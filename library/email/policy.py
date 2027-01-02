__all__ = []

__lacks__ = {
    "HTTP": "a message is written with the default policy of its class; use `EmailMessage()` or the `email.mime` classes",
    "SMTP": "a message is written with the default policy of its class, and `smtplib` sends it with network line ends",
    "SMTPUTF8": "a message is written with the default policy of its class, and `smtplib` sends it with network line ends",
    "compat32": "use the classes of `email.mime`, which write a message this way",
    "default": "use `EmailMessage()`, which writes a message this way",
}
