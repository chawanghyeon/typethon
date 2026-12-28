from email.message import Message


def named(disposition: str) -> None:
    msg = Message()
    msg["Content-Disposition"] = disposition
    print(msg.get_filename("none"))


def main() -> None:
    named("attachment; filename*=utf-8'en'%C3%A9.txt")
    named("attachment; filename*=x-none''abc.txt")
    named("attachment; filename*=x-none'en'a%20b.txt")
    named("attachment; filename*=''plain%20name.txt")


if __name__ == "__main__":
    main()
