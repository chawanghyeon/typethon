from email.message import EmailMessage
from email.utils import make_msgid


def simple() -> None:
    msg = EmailMessage()
    msg["Subject"] = "Hello"
    msg["From"] = "Ann Lee <ann@test.org>"
    msg["To"] = ", ".join(["Bob <bob@test.org>", "eve@test.org"])
    msg.set_content("one\ntwo\n")
    print(msg.as_string())
    print(msg.get_content_type(), msg.get_content_charset(), repr(msg.get_content()))
    print(msg["subject"], msg["To"], msg.get("X-None", "none"), "From" in msg)
    print(msg.get_all("to", []), msg.get_all("Cc", []), msg.get_all("Cc"))
    try:
        msg["Subject"] = "again"
    except ValueError as e:
        print(e)
    try:
        msg["X-Break"] = "a\nb"
    except ValueError as e:
        print(e)
    del msg["Subject"]
    msg["Subject"] = "again"
    print(msg.keys())


def letters() -> None:
    msg = EmailMessage()
    msg["Subject"] = "R\u00e9sum\u00e9 of the year, with a long line that needs a second one to hold all of its words"
    msg["From"] = "Zo\u00eb <zoe@test.org>"
    msg.set_content("caf\u00e9 \ud55c\uae00\n")
    print(msg.as_string())
    print(msg.as_bytes() == msg.as_string().encode(), msg["From"], repr(msg.get_content()))
    msg.set_content("long " * 40 + "\n", cte="quoted-printable")
    print(msg.as_string())
    msg.set_content("caf\u00e9\n", charset="ISO-8859-1")
    msg["Message-ID"] = "<" + "a" * 60 + "@mail.test.org>"
    msg["References"] = "<" + "b" * 40 + "@mail.test.org> <" + "c" * 70 + "@mail.test.org>"
    print(msg.as_string(), msg.get_param("charset"))


def parts() -> None:
    msg = EmailMessage()
    msg["Subject"] = "parts"
    msg.set_content("plain\n")
    msg.add_alternative("<p>html</p>\n", subtype="html")
    msg.add_attachment(b"\x00\x01\x02", maintype="application", subtype="octet-stream", filename="a b.bin")
    msg.add_attachment("a,b\n", subtype="csv", filename="\u00e9.csv")
    msg.set_boundary("outer")
    print(msg.get_content_type(), msg.is_multipart(), msg.get_boundary())
    text = msg.as_string()
    print(text.count("--outer"), text.count("Content-Type: "), text.count("MIME-Version: 1.0"))
    last = msg.get_payload(2)
    print(last.get_filename(), last.get_content_disposition(), last.is_attachment())  # type: ignore
    print(last.as_string())  # type: ignore
    data = msg.get_payload(1)
    print(data.as_string(), data.get_payload(decode=True))  # type: ignore
    try:
        msg.set_content("late")
    except TypeError as e:
        print(e)
    picture = EmailMessage()
    picture.set_content(b"\x89PNG", maintype="image", subtype="png", cid=make_msgid("one", "test"))
    print(picture.get_content_type(), "Content-ID" in picture)


def main() -> None:
    simple()
    letters()
    parts()


if __name__ == "__main__":
    main()
