from __future__ import annotations

from collections.abc import Iterator
from typing import Final, Self

from typethon import borrow, inout, own
from typethon.libraries.email.addresses.definitions import (
    format_datetime,
    formataddr,
    getaddresses,
    make_msgid,
    mktime_tz,
    parseaddr,
    parsedate,
    parsedate_to_datetime,
    parsedate_tz,
    quote,
    unquote,
)
from typethon.libraries.email.bodies.definitions import (
    Option,
    changed_option,
    coded_body,
    coded_data,
    coded_text,
    escaped_bytes,
    has_bare_line,
    header_options,
    header_value,
    one_ended,
    option_text,
    spare_boundary,
    with_boundary,
    with_marked_from,
)
from typethon.libraries.email.coding.definitions import (
    BASE64,
    HEADER_WIDTH,
    NO_LIMIT,
    PLAIN,
    QUOTED,
    Header,
    HeaderParseError,
    HeaderWriteError,
    MessageError,
    MessageParseError,
    MultipartConversionError,
    base64_body,
    body_kind,
    charset_name,
    unquoted_printable,
)
from typethon.libraries.email.dates.definitions import formatdate
from typethon.libraries.email.folding.definitions import (
    decoded_value,
    folded,
    is_single,
    unpacked_word,
)

CHECKS_NAMES: int = 0
CHECKS_LINES: int = 0
LOWERS_CHARSET: int = 0
NO_BODY: Final = 0
TEXT_BODY: Final = 1
RAW_BODY: Final = 2
PART_LIST: Final = 3


def checked_name(name: str) -> None:
    good = name != ""
    for letter in name:
        good = good and "!" <= letter <= "~" and letter != ":"
    if CHECKS_NAMES == 1 and not good:
        raise ValueError(f"Header field name contains invalid characters: {name!r}")


def shown_charset(charset: str, name: str) -> str:
    return name if LOWERS_CHARSET == 1 or charset == charset.lower() else charset


class Field:
    def __init__(self, name: str, source: str, coded: own[Header | None], modern: bool) -> None:
        self.name: str = name
        self.source: str = source
        self.value: str = decoded_value(name, source) if modern else source
        self.coded: Header | None = coded
        self.modern: bool = modern

    def text(self, modern: bool, wide: bool, width: int) -> str:
        name = self.name
        source = self.source
        if modern and self.modern:
            return folded(name, source, width, wide)
        coded = self.coded
        if coded is not None:
            return f"{name}: {coded.encode(maxlinelen=width)}\n"
        if not modern:
            header = Header(self.value, header_name=name)
            return f"{name}: {header.encode(maxlinelen=width)}\n"
        limit = NO_LIMIT if width == 0 else width
        lines = one_ended(source).split("\n")
        long = len(lines[0]) + len(name) + 2 > limit or (not wide and not source.isascii())
        for line in lines[1:]:
            long = long or len(line) > limit
        return folded(name, "".join(lines), width, wide) if long else f"{name}: " + "\n".join(lines) + "\n"


class Message:
    def __init__(self, *, ttw__modern: bool = False, ttw__leaf: bool = False, ttw__named: str = "Message") -> None:
        self.ttw__named: str = ttw__named
        self.ttw__modern: bool = ttw__modern
        self.ttw__leaf: bool = ttw__leaf
        self.ttw__fields: list[Field] = []
        self.ttw__state: int = NO_BODY
        self.ttw__body: str = ""
        self.ttw__raw: bytes = b""
        self.ttw__parts: list[Message] = []
        self.preamble: str | None = None
        self.epilogue: str | None = None
        self.ttw__spare: str = spare_boundary()

    def ttw__type_name(self) -> str:
        return self.ttw__named

    def as_string(self, unixfrom: bool = False, maxheaderlen: int | None = None) -> str:
        width = (HEADER_WIDTH if self.ttw__modern else 0) if maxheaderlen is None else maxheaderlen
        writer = Writer(False, self.ttw__modern, False)
        writer.message(self, width, unixfrom)
        return writer.taken().decode("utf-8")

    def __str__(self) -> str:
        writer = Writer(False, self.ttw__modern, self.ttw__modern)
        writer.message(self, HEADER_WIDTH if self.ttw__modern else 0, False)
        return writer.taken().decode("utf-8")

    def as_bytes(self, unixfrom: bool = False) -> bytes:
        writer = Writer(True, self.ttw__modern, False)
        writer.message(self, HEADER_WIDTH, unixfrom)
        return writer.taken()

    def __bytes__(self) -> bytes:
        return self.as_bytes()

    def is_multipart(self) -> bool:
        return self.ttw__state == PART_LIST

    def is_attachment(self) -> bool:
        return self.get_content_disposition() == "attachment"

    def attach(self: inout[Self], payload: own[Message]) -> None:
        if self.ttw__leaf:
            raise MultipartConversionError("Cannot attach additional subparts to non-multipart/*")
        if self.ttw__state == TEXT_BODY or self.ttw__state == RAW_BODY:
            raise TypeError("Attach is not valid on a message with a non-multipart payload")
        self.ttw__state = PART_LIST
        self.ttw__parts.append(payload)

    def get_payload(self, i: int | None = None, decode: bool = False) -> str:
        if self.ttw__state == PART_LIST or i is not None:
            raise NotImplementedError("typethon gives the parts of a message one by one; write `get_payload(0)`")
        if self.ttw__state == NO_BODY:
            raise NotImplementedError("the message has no payload yet; call `set_payload` or `set_content` first")
        if self.ttw__state == TEXT_BODY:
            return self.ttw__body
        charset = self.get_content_charset()
        return self.ttw__raw.decode("ascii" if charset is None else charset, "replace")

    def ttw__get_payload__part(self, i: int, decode: bool = False) -> borrow[Message]:
        if self.ttw__state != PART_LIST:
            raise TypeError(f"Expected list, got <class '{'NoneType' if self.ttw__state == NO_BODY else 'str'}'>")
        if decode:
            raise NotImplementedError("a message of several parts has no bytes; leave out `decode=True`")
        return self.ttw__parts[i]

    def ttw__get_payload__decoded(self, i: int | None = None, decode: bool = True) -> bytes | None:
        if not decode:
            raise NotImplementedError("leave out `decode=False`: `get_payload()` gives the text")
        if self.ttw__state == PART_LIST or self.ttw__state == NO_BODY:
            return None
        return self.ttw__decoded()

    def ttw__payload_bytes(self) -> bytes:
        return self.ttw__raw if self.ttw__state == RAW_BODY else escaped_bytes(self.ttw__body)

    def ttw__decoded(self) -> bytes:
        given = self.get("content-transfer-encoding")
        coding = "" if given is None else given.strip().lower()
        data = self.ttw__payload_bytes()
        if coding == "quoted-printable":
            return unquoted_printable(data)
        if coding == "base64":
            return unpacked_word("".join(data.decode("latin-1").split()))
        if coding in ("x-uuencode", "uuencode", "uue", "x-uue"):
            raise NotImplementedError("typethon has no uuencode; send the part as base64")
        return data

    def ttw__keep(self: inout[Self], payload: str | bytes) -> None:
        self.ttw__parts = []
        self.ttw__body = ""
        self.ttw__raw = b""
        if isinstance(payload, str):
            self.ttw__state = TEXT_BODY
            self.ttw__body = payload
        elif payload.isascii():
            self.ttw__state = TEXT_BODY
            self.ttw__body = payload.decode("ascii")
        else:
            self.ttw__state = RAW_BODY
            self.ttw__raw = payload

    def set_payload(self: inout[Self], payload: str | bytes, charset: str | None = None) -> None:
        if charset is None:
            self.ttw__keep(payload)
            return
        name = charset_name(charset)
        data = payload.encode(name) if isinstance(payload, str) else payload
        self.ttw__keep(data)
        self.set_charset(name)

    def set_charset(self: inout[Self], charset: str | None) -> None:
        if charset is None:
            self.del_param("charset")
            return
        name = charset_name(charset)
        if "MIME-Version" not in self:
            self.add_header("MIME-Version", "1.0")
        if "Content-Type" in self:
            self.set_param("charset", name)
        else:
            self["Content-Type"] = "text/plain; " + option_text("charset", name)
        if "Content-Transfer-Encoding" in self:
            return
        kind = body_kind(name)
        if kind == PLAIN:
            encode_7or8bit(self)
            return
        if self.ttw__state != NO_BODY:
            text = self.ttw__body
            data = self.ttw__raw if self.ttw__state == RAW_BODY else text.encode("ascii" if text.isascii() else name)
            coded = coded_body(data, kind)
            self.ttw__keep(coded)
        self.add_header("Content-Transfer-Encoding", "base64" if kind == BASE64 else "quoted-printable")

    def ttw__find(self, name: str) -> int:
        wanted = name.lower()
        for at in range(len(self.ttw__fields)):
            if self.ttw__fields[at].name.lower() == wanted:
                return at
        return -1

    def ttw__made(self, name: str, val: str | Header) -> Field:
        checked_name(name)
        if self.ttw__modern:
            text = val if isinstance(val, str) else str(val)
            if len(text.splitlines()) > 1:
                raise ValueError("Header values may not contain linefeed or carriage return characters")
            return Field(name, text, None, True)
        if isinstance(val, Header):
            return Field(name, str(val), val.ttw__copied(), False)
        return Field(name, val, None, False)

    def __setitem__(self: inout[Self], name: str, val: str | Header) -> None:
        if self.ttw__modern and is_single(name) and self.ttw__find(name) >= 0:
            raise ValueError(f"There may be at most 1 {name} headers in a message")
        field = self.ttw__made(name, val)
        self.ttw__fields.append(field)

    def __delitem__(self: inout[Self], name: str) -> None:
        at = self.ttw__find(name)
        while at >= 0:
            del self.ttw__fields[at]
            at = self.ttw__find(name)

    def __getitem__(self, name: str) -> str | None:
        return self.get(name)

    def __contains__(self, name: str) -> bool:
        return self.ttw__find(name) >= 0

    def __len__(self) -> int:
        return len(self.ttw__fields)

    def __iter__(self) -> Iterator[str]:
        for field in self.ttw__fields:
            yield field.name

    def keys(self) -> list[str]:
        return [field.name for field in self.ttw__fields]

    def values(self) -> list[str]:
        return [field.value for field in self.ttw__fields]

    def items(self) -> list[tuple[str, str]]:
        return [(field.name, field.value) for field in self.ttw__fields]

    def get(self, name: str, failobj: str | None = None) -> str | None:
        at = self.ttw__find(name)
        if at < 0:
            return failobj
        return self.ttw__fields[at].value

    def ttw__get__text(self, name: str, failobj: str) -> str:
        at = self.ttw__find(name)
        if at < 0:
            return failobj
        return self.ttw__fields[at].value

    def get_all(self, name: str, failobj: list[str] | None = None) -> list[str] | None:
        wanted = name.lower()
        found = [field.value for field in self.ttw__fields if field.name.lower() == wanted]
        if len(found) > 0:
            return found
        return None if failobj is None else list(failobj)

    def ttw__get_all__list(self, name: str, failobj: list[str]) -> list[str]:
        found = self.get_all(name)
        return list(failobj) if found is None else found

    def add_header(
        self: inout[Self], _name: str, _value: str | None, **_params: str | tuple[str, str, str] | None
    ) -> None:
        self[_name] = header_value(_value, _params)

    def replace_header(self: inout[Self], _name: str, _value: str | Header) -> None:
        at = self.ttw__find(_name)
        if at < 0:
            raise KeyError(_name.lower())
        name = self.ttw__fields[at].name
        field = self.ttw__made(name, _value)
        self.ttw__fields[at] = field

    def get_content_type(self) -> str:
        value = self.get("content-type")
        kind = "text/plain" if value is None else value.partition(";")[0].strip().lower()
        return kind if kind.count("/") == 1 else "text/plain"

    def get_content_maintype(self) -> str:
        return self.get_content_type().partition("/")[0]

    def get_content_subtype(self) -> str:
        return self.get_content_type().partition("/")[2]

    def get_content_disposition(self) -> str | None:
        value = self.get("content-disposition")
        return None if value is None else value.partition(";")[0].strip().lower()

    def get_content_charset(self, failobj: str | None = None) -> str | None:
        value = self.get_param("charset")
        return failobj if value is None or not value.isascii() else value.lower()

    def ttw__options(self, header: str) -> list[Option]:
        value = self.get(header)
        if value is None:
            return []
        return header_options(value)

    def get_param(self, param: str, failobj: str | None = None, header: str = "content-type") -> str | None:
        wanted = param.lower()
        for option in self.ttw__options(header):
            if option.name.lower() == wanted:
                return option.value
        return failobj

    def set_param(
        self: inout[Self], param: str, value: str, header: str = "Content-Type", *, replace: bool = False
    ) -> None:
        before = self.get(header)
        given = "text/plain" if before is None and header.lower() == "content-type" else before
        text = option_text(param, value) if given is None else changed_option(given, param, value)
        if text == before:
            return
        if replace:
            self.replace_header(header, text)
        else:
            del self[header]
            self[header] = text

    def del_param(self: inout[Self], param: str, header: str = "content-type") -> None:
        before = self.get(header)
        if before is None:
            return
        wanted = param.lower()
        text = "; ".join([o.shown() for o in header_options(before) if o.name.lower() != wanted])
        if text != before:
            del self[header]
            self[header] = text

    def get_filename(self, failobj: str | None = None) -> str | None:
        name = self.get_param("filename", None, "content-disposition")
        if name is None:
            name = self.get_param("name")
        return failobj if name is None else name.strip()

    def get_boundary(self, failobj: str | None = None) -> str | None:
        value = self.get_param("boundary")
        return failobj if value is None else value.rstrip()

    def set_boundary(self: inout[Self], boundary: str) -> None:
        value = self.get("content-type")
        if value is None:
            raise HeaderParseError("No Content-Type header found")
        self.replace_header("content-type", with_boundary(value, boundary))

    def get_content(self) -> str:
        main = self.get_content_maintype()
        if main == "multipart":
            raise KeyError(self.get_content_type())
        if main != "text":
            raise NotImplementedError("typethon gives the content of a text part; write `get_payload(decode=True)`")
        if self.ttw__state == NO_BODY:
            raise AttributeError("'NoneType' object has no attribute 'decode'")
        charset = self.get_param("charset")
        return self.ttw__decoded().decode("ascii" if charset is None else charset, "replace")

    def clear(self: inout[Self]) -> None:
        self.ttw__fields = []
        self.ttw__drop_payload()

    def ttw__drop_payload(self: inout[Self]) -> None:
        self.ttw__state = NO_BODY
        self.ttw__body = ""
        self.ttw__raw = b""
        self.ttw__parts = []

    def clear_content(self: inout[Self]) -> None:
        self.ttw__take_content_fields()
        self.ttw__drop_payload()

    def ttw__take_content_fields(self: inout[Self]) -> list[Field]:
        taken: list[Field] = []
        at = 0
        while at < len(self.ttw__fields):
            if self.ttw__fields[at].name.lower().startswith("content-"):
                field = self.ttw__fields.pop(at)
                taken.append(field)
            else:
                at += 1
        return taken

    def set_content(
        self: inout[Self],
        string: str,
        subtype: str = "plain",
        charset: str = "utf-8",
        cte: str | None = None,
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        name = charset_name(charset)
        coding, payload = coded_text(string, name, cte)
        self.ttw__start_content("text", subtype)
        self.ttw__keep(payload)
        self.set_param("charset", shown_charset(charset, name), replace=True)
        self["Content-Transfer-Encoding"] = coding
        self.ttw__finish_content(disposition, filename, cid, params)

    def ttw__set_content__data(
        self: inout[Self],
        string: bytes,
        maintype: str,
        subtype: str,
        cte: str = "base64",
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        payload = coded_data(string, cte)
        self.ttw__start_content(maintype, subtype)
        self.ttw__keep(payload)
        self["Content-Transfer-Encoding"] = cte
        self.ttw__finish_content(disposition, filename, cid, params)

    def ttw__start_content(self: inout[Self], maintype: str, subtype: str) -> None:
        if not self.ttw__modern:
            raise AttributeError("'Message' object has no attribute 'set_content'")
        if self.get_content_maintype() == "multipart":
            raise TypeError("set_content not valid on multipart")
        self.clear_content()
        self["Content-Type"] = f"{maintype}/{subtype}"

    def ttw__finish_content(
        self: inout[Self],
        disposition: str | None,
        filename: str | None,
        cid: str | None,
        params: dict[str, str] | None,
    ) -> None:
        if disposition is not None:
            self["Content-Disposition"] = disposition
        elif filename is not None:
            self["Content-Disposition"] = "attachment"
        if filename is not None:
            self.set_param("filename", filename, "Content-Disposition", replace=True)
        if cid is not None:
            self["Content-ID"] = cid
        if params is not None:
            for key, value in params.items():
                self.set_param(key, value)
        if "MIME-Version" not in self:
            self["MIME-Version"] = "1.0"

    def ttw__make_multipart(self: inout[Self], subtype: str, barred: str, boundary: str | None) -> None:
        if not self.ttw__modern:
            raise AttributeError(f"'Message' object has no attribute 'make_{subtype}'")
        if self.get_content_maintype() == "multipart":
            now = self.get_content_subtype()
            if now == subtype or now in barred.split():
                raise ValueError(f"Cannot convert {now} to {subtype}")
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.ttw__fields = self.ttw__take_content_fields()
        filled = len(part.ttw__fields) > 0
        part.ttw__state = self.ttw__state
        part.ttw__body = self.ttw__body
        part.ttw__raw = self.ttw__raw
        while len(self.ttw__parts) > 0:
            held = self.ttw__parts.pop(0)
            part.ttw__parts.append(held)
        self.ttw__drop_payload()
        self.ttw__state = PART_LIST
        if filled:
            self.ttw__parts.append(part)
        self["Content-Type"] = "multipart/" + subtype
        if boundary is not None:
            self.set_param("boundary", boundary)

    def make_related(self: inout[Self], boundary: str | None = None) -> None:
        self.ttw__make_multipart("related", "alternative mixed", boundary)

    def make_alternative(self: inout[Self], boundary: str | None = None) -> None:
        self.ttw__make_multipart("alternative", "mixed", boundary)

    def make_mixed(self: inout[Self], boundary: str | None = None) -> None:
        self.ttw__make_multipart("mixed", "", boundary)

    def ttw__add_part(self: inout[Self], subtype: str, barred: str, part: own[Message], disposition: str) -> None:
        if self.get_content_type() != "multipart/" + subtype:
            self.ttw__make_multipart(subtype, barred, None)
        if disposition != "" and "Content-Disposition" not in part:
            part["Content-Disposition"] = disposition
        self.attach(part)

    def add_alternative(
        self: inout[Self],
        string: str,
        subtype: str = "plain",
        charset: str = "utf-8",
        cte: str | None = None,
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self.ttw__add_part("alternative", "mixed", part, "")

    def ttw__add_alternative__data(
        self: inout[Self],
        string: bytes,
        maintype: str,
        subtype: str,
        cte: str = "base64",
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.ttw__set_content__data(string, maintype, subtype, cte, disposition, filename, cid, params)
        self.ttw__add_part("alternative", "mixed", part, "")

    def add_related(
        self: inout[Self],
        string: str,
        subtype: str = "plain",
        charset: str = "utf-8",
        cte: str | None = None,
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self.ttw__add_part("related", "alternative mixed", part, "inline")

    def ttw__add_related__data(
        self: inout[Self],
        string: bytes,
        maintype: str,
        subtype: str,
        cte: str = "base64",
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.ttw__set_content__data(string, maintype, subtype, cte, disposition, filename, cid, params)
        self.ttw__add_part("related", "alternative mixed", part, "inline")

    def add_attachment(
        self: inout[Self],
        string: str,
        subtype: str = "plain",
        charset: str = "utf-8",
        cte: str | None = None,
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self.ttw__add_part("mixed", "", part, "attachment")

    def ttw__add_attachment__data(
        self: inout[Self],
        string: bytes,
        maintype: str,
        subtype: str,
        cte: str = "base64",
        disposition: str | None = None,
        filename: str | None = None,
        cid: str | None = None,
        params: dict[str, str] | None = None,
    ) -> None:
        part = Message(ttw__modern=True, ttw__named=self.ttw__named)
        part.ttw__set_content__data(string, maintype, subtype, cte, disposition, filename, cid, params)
        self.ttw__add_part("mixed", "", part, "attachment")


class Writer:
    def __init__(self, binary: bool, modern: bool, wide: bool) -> None:
        self.binary: bool = binary
        self.modern: bool = modern
        self.wide: bool = wide
        self.sending: bool = False
        self.marks: bool = False
        self.out: list[bytes] = []

    def taken(self) -> bytes:
        return b"".join(self.out)

    def write(self: inout[Self], text: str) -> None:
        self.out.append(text.encode("ascii" if self.binary else "utf-8"))

    def lines(self: inout[Self], text: str) -> None:
        for at, line in enumerate(one_ended(with_marked_from(text) if self.marks else text).split("\n")):
            if at > 0:
                self.write("\n")
            self.write(line)

    def put(self: inout[Self], one: Field, width: int) -> None:
        text = one.text(self.modern, self.wide, width)
        if CHECKS_LINES == 1 and has_bare_line(text):
            raise HeaderWriteError(f"folded header contains newline: {text!r}")
        self.out.append(text.encode("ascii" if self.binary and not self.wide else "utf-8"))

    def message(self: inout[Self], msg: Message, width: int, unixfrom: bool) -> None:
        if unixfrom:
            raise NotImplementedError("typethon writes a message without its `From ` line; leave `unixfrom` out")
        coding = ""
        boundary = ""
        added = ""
        if msg.get_content_maintype() == "multipart" and (msg.ttw__state == PART_LIST or msg.ttw__state == NO_BODY):
            given = msg.get_boundary()
            boundary = "" if given is None else given
            added = msg.ttw__spare if boundary == "" else ""
        elif msg.ttw__state == RAW_BODY and not self.binary and msg.get_param("charset") is not None:
            coding = recoded_kind(msg)
        self.headers(msg, width, coding, added)
        self.write("\n")
        self.payload(msg, width, coding, boundary + added)

    def headers(self: inout[Self], msg: Message, width: int, coding: str, boundary: str) -> None:
        hidden = self.sending and b"\n" not in self.out
        for field in msg.ttw__fields:
            name = field.name.lower()
            if name == "content-type" and (boundary != "" or coding != ""):
                value = rewritten_type(msg, field.value, boundary)
                self.put(Field(field.name, value, None, field.modern), width)
            elif name == "content-transfer-encoding" and coding != "":
                self.put(Field(field.name, coding, None, field.modern), width)
            elif not hidden or name not in ("bcc", "resent-bcc"):
                self.put(field, width)
        if coding != "" and "Content-Transfer-Encoding" not in msg:
            self.put(Field("Content-Transfer-Encoding", coding, None, msg.ttw__modern), width)

    def payload(self: inout[Self], msg: Message, width: int, coding: str, boundary: str) -> None:
        if boundary != "":
            self.multipart(msg, 0 if msg.get_content_subtype() == "signed" else width, boundary)
        elif msg.ttw__state == PART_LIST:
            if msg.get_content_maintype() != "message":
                raise TypeError("string payload expected: <class 'list'>")
            self.message(msg.ttw__parts[0], width, False)
        elif msg.ttw__state == TEXT_BODY:
            if msg.get_content_maintype() in ("message", "multipart"):
                self.write(msg.ttw__body)
            else:
                self.lines(msg.ttw__body)
        elif msg.ttw__state == RAW_BODY:
            self.raw(msg, coding)

    def raw(self: inout[Self], msg: Message, coding: str) -> None:
        if self.binary:
            text = msg.ttw__raw.decode("latin-1")
            self.out.append(one_ended(with_marked_from(text) if self.marks else text).encode("latin-1"))
        elif coding == "base64" or coding == "quoted-printable":
            self.lines(coded_body(msg.ttw__raw, BASE64 if coding == "base64" else QUOTED))
        else:
            self.lines(msg.get_payload())

    def multipart(self: inout[Self], msg: Message, width: int, boundary: str) -> None:
        preamble = msg.preamble
        if preamble is not None:
            self.lines(preamble)
            self.write("\n")
        self.write(f"--{boundary}\n")
        for at in range(len(msg.ttw__parts)):
            if at > 0:
                self.write(f"\n--{boundary}\n")
            self.message(msg.ttw__parts[at], width, False)
        self.write(f"\n--{boundary}--\n")
        epilogue = msg.epilogue
        if epilogue is not None:
            self.lines(epilogue)


def rewritten_type(msg: Message, value: str, boundary: str) -> str:
    charset = msg.get_param("charset")
    if boundary != "" or charset is None:
        return with_boundary(value, boundary)
    return changed_option(value, "charset", charset_name(charset))


def recoded_kind(msg: Message) -> str:
    charset = msg.get_param("charset")
    kind = PLAIN if charset is None else body_kind(charset_name(charset))
    if kind == PLAIN:
        return "8bit"
    return "base64" if kind == BASE64 else "quoted-printable"


def sent_bytes(msg: Message, wide: bool) -> bytes:
    if wide and not msg.ttw__modern:
        raise TypeError("'utf8' is an invalid keyword argument for Compat32")
    writer = Writer(True, msg.ttw__modern, wide)
    writer.sending = True
    writer.marks = not wide
    writer.message(msg, HEADER_WIDTH, False)
    return writer.taken().replace(b"\n", b"\r\n")


def encode_base64(msg: inout[Message]) -> None:
    text = base64_body(msg.ttw__decoded())
    msg.ttw__keep(text)
    msg["Content-Transfer-Encoding"] = "base64"


def encode_7or8bit(msg: inout[Message]) -> None:
    empty = msg.ttw__state == NO_BODY or msg.ttw__state == PART_LIST
    plain = empty or msg.ttw__decoded().isascii()
    msg["Content-Transfer-Encoding"] = "7bit" if plain else "8bit"


def encode_noop(msg: Message) -> None:
    return None


class EmailMessage(Message):
    pass


class MIMEText(Message):
    pass


class MIMEBase(Message):
    pass


class MIMEMultipart(Message):
    pass


class MIMEApplication(Message):
    pass


def new_message() -> Message:
    return Message(ttw__modern=True, ttw__named="EmailMessage")


def typed_message(
    kind: str, maintype: str, subtype: str, params: dict[str, str | tuple[str, str, str] | None]
) -> Message:
    made = Message(ttw__leaf=kind == "MIMEApplication", ttw__named=kind)
    made["Content-Type"] = header_value(f"{maintype}/{subtype}", params)
    made["MIME-Version"] = "1.0"
    return made


def new_text(_text: str, _subtype: str = "plain", _charset: str | None = None) -> Message:
    charset = ("us-ascii" if _text.isascii() else "utf-8") if _charset is None else _charset
    made = Message(ttw__leaf=True, ttw__named="MIMEText")
    made["Content-Type"] = f"text/{_subtype}; " + option_text("charset", charset)
    made["MIME-Version"] = "1.0"
    made.set_payload(_text, charset)
    return made


def new_base(_maintype: str, _subtype: str, **_params: str | tuple[str, str, str] | None) -> Message:
    return typed_message("MIMEBase", _maintype, _subtype, _params)


def new_multipart(
    _subtype: str = "mixed", boundary: str | None = None, **_params: str | tuple[str, str, str] | None
) -> Message:
    made = typed_message("MIMEMultipart", "multipart", _subtype, _params)
    made.ttw__state = PART_LIST
    if boundary is not None and boundary != "":
        made.set_boundary(boundary)
    return made


def new_application(
    _data: str | bytes, _subtype: str = "octet-stream", **_params: str | tuple[str, str, str] | None
) -> Message:
    made = typed_message("MIMEApplication", "application", _subtype, _params)
    made.set_payload(_data)
    encode_base64(made)
    return made


__all__ = [
    "EmailMessage",
    "Header",
    "HeaderParseError",
    "HeaderWriteError",
    "MIMEApplication",
    "MIMEBase",
    "MIMEMultipart",
    "MIMEText",
    "Message",
    "MessageError",
    "MessageParseError",
    "MultipartConversionError",
    "encode_7or8bit",
    "encode_base64",
    "encode_noop",
    "format_datetime",
    "formataddr",
    "formatdate",
    "getaddresses",
    "make_msgid",
    "mktime_tz",
    "parseaddr",
    "parsedate",
    "parsedate_to_datetime",
    "parsedate_tz",
    "quote",
    "unquote",
]
