from email.message import Message
from email.mime.base import MIMEBase


def shown(part: Message) -> None:
    print(part["Content-Disposition"])
    print(part.get_filename())
    print(part.get_param("size", None, "content-disposition"))


def main() -> None:
    for name in ["dir\\", "a\\b.txt", 'say "hi"', "two;parts\\"]:
        part = MIMEBase("application", "octet-stream")
        part.add_header("Content-Disposition", "attachment", filename=name, size="5")
        shown(part)


if __name__ == "__main__":
    main()
