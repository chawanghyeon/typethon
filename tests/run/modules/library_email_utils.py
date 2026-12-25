import re
from datetime import datetime, timedelta, timezone
from email import utils
from email.header import Header
from email.utils import formataddr, getaddresses, make_msgid, parseaddr, parsedate_to_datetime


def addresses() -> None:
    for text in (
        "Ann Lee <ann@test.org>",
        '"Lee, Ann" <ann@test.org>',
        "ann@test.org",
        "ann@test.org (Ann)",
        "<ann@test.org>",
        "",
        "Ann",
    ):
        print(parseaddr(text))
    print(getaddresses(["Ann <a@test>, b@test", '"C, D" <c@test>']))
    for name in ("", "Ann Lee", "Lee, Ann", 'the "one"', "Zo\u00eb"):
        print(formataddr((name, "ann@test.org")))
    print(utils.quote('a"b\\'), utils.unquote('"a b"'), utils.unquote("<c>"))


def dates() -> None:
    print(utils.formatdate(0), utils.formatdate(1700000000.5, usegmt=True), utils.formatdate(-1))
    seoul = timezone(timedelta(hours=9))
    moment = datetime(2024, 2, 29, 13, 5, 7, tzinfo=seoul)
    print(utils.format_datetime(moment), "|", utils.format_datetime(datetime(2024, 1, 2)))
    print(utils.format_datetime(datetime(2024, 1, 2, tzinfo=timezone.utc), usegmt=True))  # noqa: UP017
    for text in (
        "Thu, 29 Feb 2024 13:05:07 +0900",
        "29 Feb 2024 13:05:07 -0000",
        "Tue, 02 Jan 2024 00:00:00 GMT",
        "Tue, 2 Jan 24 01:02 EST",
    ):
        found = parsedate_to_datetime(text)
        print(found, found.tzinfo is None)
    print(parsedate_to_datetime("Thu, 29 Feb 2024 13:05:07 +0900") == moment)
    print(utils.parsedate_tz("Thu, 29 Feb 2024 13:05:07 +0900"), utils.parsedate("nothing here"))
    try:
        parsedate_to_datetime("not a date")
    except ValueError as e:
        print(e)


def names() -> None:
    made = make_msgid(domain="test.org")
    print(re.fullmatch(r"<\d+\.\d+\.\d+@test\.org>", made) is not None, made == make_msgid(domain="test.org"))
    print(re.fullmatch(r"<\d+\.\d+\.\d+\.part@test>", make_msgid("part", "test")) is not None)
    print(Header("plain").encode(), Header("caf\u00e9", "utf-8").encode(), str(Header("caf\u00e9")))
    print(Header("word " * 30, header_name="Subject").encode())
    header = Header("one", "utf-8")
    header.append("two \u00fc", "iso-8859-1")
    print(header.encode(), "|", header)


def main() -> None:
    addresses()
    dates()
    names()


if __name__ == "__main__":
    main()
