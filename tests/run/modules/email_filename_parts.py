from email.message import Message


def named(disposition: str) -> None:
    msg = Message()
    msg["Content-Type"] = "application/pdf"
    msg["Content-Disposition"] = disposition
    print(msg.get_filename("none"))


def main() -> None:
    named('attachment; filename="plain.pdf"')
    named('attachment; filename*0="a long "; filename*1="name.pdf"')
    named('attachment; filename*1="name.pdf"; filename*0="a long "')
    named("attachment; filename*0*=utf-8''%C3%A9t%C3%A9; filename*1=\" one.pdf\"")
    named("attachment; filename*0*=utf-8''%C3%A9; filename*1*=%C3%A8.pdf")


if __name__ == "__main__":
    main()
