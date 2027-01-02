from _mail_message import EmailMessage, Message

__all__ = ["EmailMessage", "Message"]

__lacks__ = {
    "MIMEPart": "use `EmailMessage`",
}
