import smtplib
from datetime import UTC, datetime, timedelta, timezone
from email.message import EmailMessage, Message
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import format_datetime, formataddr, parseaddr, parsedate_to_datetime
from http.client import HTTPMessage
from urllib.error import HTTPError


def report(to: list[str], rows: dict[str, int]) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = "Monthly report: été"
    msg["From"] = formataddr(("Ann Lee", "ann@test.org"))
    msg["To"] = ", ".join(to)
    msg["Date"] = format_datetime(datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC))
    msg.set_content("\n".join(f"{name}: {count}" for name, count in rows.items()))
    msg.add_attachment(b"a,b\n1,2\n", maintype="text", subtype="csv", filename="rows.csv")
    return msg


def kinds(msg: Message) -> list[str]:
    return [f"{key}={value}" for key, value in msg.items() if key.startswith("Content")]


def main() -> None:
    msg = report(["bob@test.org", "eve@test.org"], {"a": 1, "b": 2})
    print(msg["Subject"], msg["To"], msg.get_content_type(), msg.is_multipart())
    for at in range(2):
        part = msg.get_payload(at)
        print(part.get_content_type(), part.get_filename(), kinds(part))
    outer = MIMEMultipart("alternative", boundary="b")
    outer.attach(MIMEText("plain"))
    outer.attach(MIMEText("<b>x</b>", "html"))
    print(outer.as_string())
    when = parsedate_to_datetime("Wed, 04 Mar 2026 05:06:07 +0900")
    print(when, when == datetime(2026, 3, 4, 5, 6, 7, tzinfo=timezone(timedelta(hours=9))))
    print(parseaddr('"Lee, Ann" <ann@test.org>'), smtplib.quoteaddr("<ann@test.org>"))
    try:
        raise smtplib.SMTPSenderRefused(550, b"no", "ann@test.org")
    except smtplib.SMTPResponseException as error:
        print(repr(error), error, error.args, error.smtp_code, error.smtp_error)
    refused = HTTPError("http://a.b/c", 404, "Not Found", HTTPMessage(), None)
    print(refused, refused.headers.get("x", "none"))


if __name__ == "__main__":
    main()
