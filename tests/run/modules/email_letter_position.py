from email.message import Message
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart


def written(msg: Message) -> None:
    try:
        print(msg.as_bytes())
    except UnicodeEncodeError as e:
        print(e)


def part_of(text: str) -> MIMEBase:
    part = MIMEBase("text", "plain")
    part.set_payload(text)
    return part


def main() -> None:
    print(part_of("ab\ncd\u00e9 and \u00e8\nend").as_string())
    written(part_of("ab\ncd\u00e9 and \u00e8\nend"))
    whole = MIMEMultipart("mixed", boundary="B")
    whole.attach(part_of("one\ntwo\nthr\u00e9e"))
    written(whole)
    written(part_of("plain\ntext"))


if __name__ == "__main__":
    main()
