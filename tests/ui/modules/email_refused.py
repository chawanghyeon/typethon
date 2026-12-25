import email
from email.header import decode_header
from email.headerregistry import Address
from email.message import EmailMessage, Message, MIMEPart
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.policy import SMTP
from email.utils import localtime


class Letter(EmailMessage):
    pass


class Note(Message):
    pass


def main() -> None:
    message = EmailMessage(policy=SMTP)
    message["Subject"] = "a"
    print(email.message_from_string("Subject: a\n\nb"), decode_header("a"), localtime())
    print(Address("Ann", "ann", "test.org"), MIMEPart())
    print(MIMEMultipart(_subparts=[MIMEText("a")]), MIMEApplication(b"a", _encoder=print))
    Letter()


if __name__ == "__main__":
    main()
