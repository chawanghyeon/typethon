from email.mime.base import MIMEBase


def decoded(text: str) -> None:
    part = MIMEBase("text", "plain")
    part["Content-Transfer-Encoding"] = "quoted-printable"
    part.set_payload(text)
    print(part.get_payload(decode=True))


def main() -> None:
    decoded("caf=C3=A9 =\nnext")
    decoded("if a == b:\n")
    decoded("a==3Db")
    decoded("cut at the end=")
    decoded("one hex digit =4")
    decoded("not hex =zz")
    decoded("soft =\r\nbreak =\rgone\nleft, end=\n")


if __name__ == "__main__":
    main()
