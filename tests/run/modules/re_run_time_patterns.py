import re
from collections.abc import Iterator

WORD = re.compile(r"(\w)\w*")


def field_error(pattern: str, value: str) -> str:
    try:
        if re.fullmatch(pattern, value) is None:
            return f"{value!r} does not match {pattern}"
    except re.error as e:
        return f"{pattern!r}: {e.msg} at {e.pos}, line {e.lineno}, column {e.colno}"
    return "ok"


def found(pattern: re.Pattern[str], text: str) -> list[str]:
    return pattern.findall(text)


def pieces(pattern: re.Pattern[str], text: str) -> str:
    return "/".join(pattern.split(text, 2)) + " " + pattern.sub(r"<\g<0>>", text)


def groups_of(pattern: str, text: str, flags: int = 0) -> None:
    m = re.search(pattern, text, flags)
    if m is None:
        print(pattern, "none")
        return
    print(pattern, m.span(), m.group(), m.groups(), m.groupdict(), m.lastindex, m.lastgroup)
    try:
        print(m.group(3), m[3], m.span(3))
    except IndexError as e:
        print("IndexError", e)
    try:
        print(m.group("key"), m.start("key"))
    except IndexError as e:
        print("IndexError", e)


def numbers(pattern: str, text: str) -> Iterator[str]:
    for m in re.finditer(pattern, text):
        yield m.group()


def many_groups(pattern: str, text: str) -> list[tuple[str | None, ...]]:
    return [m.groups() for m in re.finditer(pattern, text)]


def late(text: str) -> str:
    return text


def main() -> None:
    settings = {
        "port": (r"\d{2,5}", "8080"),
        "host": (r"[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)*", "example.com"),
        "name": (r"(?i:[a-z]+)", "Ann1"),
        "broken": ("ab\n(c", "x"),
        "twice": (r"(?P<a>x)(?P<a>y)", "xy"),
    }
    for key, (pattern, value) in settings.items():
        print(key, field_error(pattern, value))
    groups_of(r"(?P<key>\w+)=(\d+)?", "size= x=1")
    groups_of(r"(?P<key>\w+)=(\d+)(;)", "size= x=12;")
    groups_of(r"(a)|(b)", "zb")
    groups_of(r"^B", "a\nb", re.IGNORECASE | re.MULTILINE)
    groups_of(r"(?s)a.b", "a\nb")
    groups_of(r"(\w)\1", "hello")
    groups_of(r"(?<=\$)\d+(?!\.)", "a$150.5")
    groups_of(r"(<)?\w+(?(1)>|$)", "<ab <cd>")
    groups_of("  a # comment\n b", "ab", re.VERBOSE)
    print(list(numbers(r"\d+?", "a12b3")), list(numbers(r"-?\d+", "4 -5")))
    print(many_groups("(a)(b)?", "abaa"))
    for pattern in [re.compile(late("a+")), re.compile("(,)"), WORD]:
        print(pattern.pattern, pattern.groups, pattern.flags, found(pattern, "aa,b"), pieces(pattern, "aa,b,c,d"))
    text = late("x*")
    again = re.compile(re.compile(text))
    print(again.pattern, re.match(again, "xxy") is not None, re.compile(text).search("yx", 1) is not None)
    print(re.split(text, "axb"), re.split(late("(-)"), "a-b-c", maxsplit=1), re.split(text + "-", "ax-b"))
    print([m.span() for m in re.compile(late("b*")).finditer("abc")])
    try:
        re.compile(again, re.compile("I").groups + 2)
    except ValueError as e:
        print("ValueError", e)
    try:
        re.compile("a{" + "9" * 30 + "}")
    except OverflowError as e:
        print("OverflowError", e)


if __name__ == "__main__":
    main()
