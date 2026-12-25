from email import encoders
from email.header import Header
from email.message import Message
from email.mime.application import MIMEApplication
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def letter() -> MIMEMultipart:
    msg = MIMEMultipart("mixed", boundary="outer")
    msg["Subject"] = Header("Report \u00e9t\u00e9", "utf-8")  # type: ignore
    msg["From"] = "ann@test.org"
    msg["To"] = ", ".join(["bob@test.org", "eve@test.org"])
    msg.preamble = "This is a message of several parts."
    body = MIMEMultipart("alternative", boundary="inner")
    body.attach(MIMEText("plain text\nFrom here", "plain"))
    body.attach(MIMEText("<p>\u00e9t\u00e9</p>", "html", "utf-8"))
    msg.attach(body)
    return msg


def attached(data: bytes, name: str) -> MIMEBase:
    part = MIMEBase("application", "octet-stream")
    part.set_payload(data)
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", "attachment", filename=name)
    return part


def shown(part: Message) -> None:
    print(part.get_content_type(), part.get_filename(), part.get_content_charset(), part.is_multipart())
    print(part.keys(), part.get_payload(decode=True))


def main() -> None:
    msg = letter()
    msg.attach(attached(bytes(range(80)), "data file.bin"))
    pdf = MIMEApplication(b"%PDF-1", _subtype="pdf", name="a.pdf")
    pdf.add_header("Content-Disposition", "attachment", filename="\u00e9.pdf")
    shown(pdf)
    msg.attach(pdf)
    text = msg.as_string()
    print(text)
    print(msg.as_bytes() == text.encode(), str(msg) == text, len(msg), "subject" in msg, msg["nothing"])
    first = msg.get_payload(0)
    print(first.get_content_type(), first.get_boundary())  # type: ignore
    plain = MIMEText("one\ntwo")
    print(plain.as_string())
    shown(plain)
    plain.replace_header("Content-Type", "text/x-note")
    del plain["MIME-Version"]
    plain.add_header("X-Kind", "note", level="1")
    print(plain.items(), plain.get_param("level", header="X-Kind"), plain.get("X-None", "none"))
    try:
        plain.replace_header("X-None", "a")
    except KeyError as e:
        print("KeyError", e)
    unnamed = MIMEMultipart()
    unnamed.attach(MIMEText("a"))
    print(unnamed.as_string().count('boundary="==============='))


if __name__ == "__main__":
    main()
