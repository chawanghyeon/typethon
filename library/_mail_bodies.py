from typethon import own

from random import randrange

from _mail_addresses import quote, unquote
from _mail_coding import (
    BASE64,
    BODY_WIDTH,
    HEADER_WIDTH,
    base64_body,
    base64_length,
    quoted_body,
)
from _mail_folding import percent_bytes
from _headers import charset_text, options_in, octets

__all__ = [
    "Coded",
    "DIGITS",
    "Option",
    "Segment",
    "body_of",
    "changed_option",
    "coded_body",
    "coded_data",
    "coded_of",
    "coded_option",
    "coded_text",
    "escaped_bytes",
    "has_bare_line",
    "header_options",
    "header_value",
    "joined_option",
    "one_ended",
    "option_text",
    "segment_of",
    "sniffed",
    "spare_boundary",
    "with_boundary",
    "with_marked_from",
]

DIGITS = 1000000000


def spare_boundary() -> str:
    first, second = randrange(DIGITS), randrange(DIGITS)
    return f"{'=' * 15}{first:010d}{second:09d}=="


def escaped_bytes(text: str) -> bytes:
    if text.isascii():
        return text.encode("ascii")
    out: list[str] = []
    for letter in text:
        code = ord(letter)
        if code < 256:
            out.append(letter)
        else:
            out.append(f"\\u{code:04x}" if code < 65536 else f"\\U{code:08x}")
    return "".join(out).encode("latin-1")


def one_ended(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def with_marked_from(text: str) -> str:
    marked = text.replace("\nFrom ", "\n>From ")
    return ">" + marked if marked.startswith("From ") else marked


def has_bare_line(line: str) -> bool:
    for at in range(len(line) - 1):
        after = line[at + 1]
        if (line[at] == "\n" and after not in " \t") or (line[at] == "\r" and after not in " \t\n"):
            return True
    return False


def option_text(name: str, value: str) -> str:
    if value == "":
        return name
    if not value.isascii():
        return f"{name}*=utf-8''{percent_bytes(value.encode('utf-8'))}"
    return f'{name}="{quote(value)}"'


def coded_option(name: str, tag: tuple[str, str] | None, value: str) -> str:
    if tag is None:
        return f"{name}*={percent_bytes(value.encode('ascii'))}"
    charset, language = tag
    data = value.encode("ascii" if charset == "" else charset)
    return f"{name}*={charset}'{language}'{percent_bytes(data)}"


class Coded:
    def __init__(self, tag: tuple[str, str] | None, held: str) -> None:
        self.tag: tuple[str, str] | None = tag
        self.held: str = held

    def shown(self) -> str:
        if self.tag is None:
            return f"(None, None, {self.held!r})"
        charset, language = self.tag
        return f"({charset!r}, {language!r}, {self.held!r})"


class Option:
    def __init__(self, name: str, value: str, coded: own[Coded | None] = None) -> None:
        self.name: str = name
        self.value: str = value
        self.coded: Coded | None = coded

    def shown(self) -> str:
        if self.coded is not None:
            return coded_option(self.name, self.coded.tag, unquote(self.coded.held))
        return option_text(self.name, self.value)

    def kept(self) -> str:
        if self.coded is not None:
            return f"{self.name}={self.coded.shown()}"
        return f'{self.name}="{quote(self.value)}"'


class Segment:
    def __init__(self, name: str, place: int, data: bytes, coded: bool) -> None:
        self.name: str = name
        self.place: int = place
        self.data: bytes = data
        self.coded: bool = coded


def segment_of(key: str, value: str) -> Segment | None:
    name, star, rest = key.partition("*")
    coded = rest == "" or rest.endswith("*")
    number = rest.removesuffix("*")
    if star == "" or name == "" or (rest != "" and not (number.isascii() and number.isdigit())):
        return None
    data = octets(value) if coded else escaped_bytes(value)
    return Segment(name, int(number) if number != "" and len(number) < 18 else -1, data, coded)


def coded_of(name: str, tag: tuple[str, str] | None, data: bytes) -> Option:
    held = '"' + data.decode("latin-1") + '"'
    value = charset_text(unquote(held).encode("latin-1"), "us-ascii" if tag is None else tag[0])
    return Option(name, value, Coded(tag, held))


def joined_option(name: str, numbered: list[Segment]) -> Option:
    wanted = [s for s in numbered if s.name == name]
    places = sorted([(s.place, at) for at, s in enumerate(wanted)])
    data = b"".join([wanted[at].data for _, at in places])
    if not any([s.coded for s in wanted]):
        return Option(name, unquote(f'"{data.decode("latin-1")}"'))
    parts = data.split(b"'", 2)
    if len(parts) < 3:
        return coded_of(name, None, data)
    return coded_of(name, (parts[0].decode("latin-1"), parts[1].decode("latin-1")), parts[2])


def header_options(text: str) -> list[Option]:
    texts = options_in(text)
    out = [Option(texts[0], "")]
    numbered: list[Segment] = []
    names: dict[str, bool] = {}
    for option in texts[1:]:
        if option == "":
            continue
        name, _, value = option.partition("=")
        key, given = name.strip().lower(), unquote(value.strip())
        segment = segment_of(key, given)
        if segment is None:
            out.append(Option(key, given))
        else:
            names[segment.name] = True
            numbered.append(segment)
    for name in names:
        out.append(joined_option(name, numbered))
    return out


def header_value(value: str | None, params: dict[str, str | tuple[str, str, str] | None]) -> str:
    out: list[str] = []
    if value is not None:
        out.append(value)
    for key, given in params.items():
        name = key.replace("_", "-")
        if given is None:
            out.append(name)
        elif isinstance(given, str):
            out.append(option_text(name, given))
        else:
            charset, language, text = given
            out.append(coded_option(name, (charset, language), text))
    return "; ".join(out)


def changed_option(given: str, param: str, value: str) -> str:
    out: list[str] = []
    wanted = param.lower()
    known = False
    for option in header_options(given):
        if option.name.lower() == wanted:
            out.append(option_text(param, value))
            known = known or option.value != ""
        else:
            out.append(option.shown())
    return "; ".join(out) if known else f"{given}; {option_text(param, value)}"


def with_boundary(value: str, boundary: str) -> str:
    out: list[str] = []
    known = False
    for at, option in enumerate(header_options(value)):
        if option.name == "boundary":
            out.append(f'boundary="{boundary}"')
            known = True
        else:
            out.append(option.kept() if at > 0 else option.name)
    if not known:
        out.append(f'boundary="{boundary}"')
    return "; ".join(out)


def coded_body(data: bytes, kind: int) -> str:
    if kind == BASE64:
        return base64_body(data)
    return quoted_body(data, BODY_WIDTH)


def body_of(lines: list[bytes]) -> bytes:
    return b"\n".join(lines) + b"\n"


def sniffed(lines: list[bytes]) -> tuple[str, str | bytes]:
    longest = 0
    for line in lines:
        longest = max(longest, len(line))
    data = body_of(lines)
    if longest <= HEADER_WIDTH:
        if data.isascii():
            return ("7bit", data.decode("ascii"))
        return ("8bit", data)
    sample = body_of(lines[:10])
    if len(quoted_body(sample, HEADER_WIDTH)) > base64_length(len(sample)) + 1:
        return ("base64", base64_body(data))
    return ("quoted-printable", quoted_body(data, HEADER_WIDTH))


def coded_text(text: str, charset: str, cte: str | None) -> tuple[str, str | bytes]:
    lines = text.encode(charset).splitlines()
    if cte is None:
        return sniffed(lines)
    data = body_of(lines)
    if cte == "7bit":
        return (cte, data.decode("ascii"))
    if cte == "8bit":
        return (cte, data)
    if cte == "quoted-printable":
        return (cte, quoted_body(data, HEADER_WIDTH))
    if cte == "base64":
        return (cte, base64_body(data))
    raise ValueError(f"Unknown content transfer encoding {cte}")


def coded_data(data: bytes, cte: str) -> str | bytes:
    if cte == "base64":
        return base64_body(data)
    if cte == "7bit":
        return data.decode("ascii")
    if cte == "8bit" or cte == "binary":
        return data
    raise NotImplementedError(f"typethon sends bytes as base64, 7bit, 8bit or binary, not {cte}")
