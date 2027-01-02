from email import message_from_string, policy
from email.charset import Charset
from email.header import decode_header
from email.parser import BytesParser
from email.message import EmailMessage
from email.policy import SMTP
from smtplib import LMTP


def main() -> None:
    msg = EmailMessage()
    msg["Subject"] = 3
    msg.add_attachment(b"abc", filename="a.bin")
    part = msg.get_payload(0)
    print(part.get_content_type(), part.nothing)


if __name__ == "__main__":
    main()
