from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout, own
from _mail_bodies import (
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
from _mail_coding import (
    BASE64,
    HEADER_WIDTH,
    NO_LIMIT,
    PLAIN,
    QUOTED,
    Header,
    HeaderParseError,
    HeaderWriteError,
    MultipartConversionError,
    base64_body,
    body_kind,
    charset_name,
    unquoted_printable,
)
from _mail_folding import (
    decoded_value,
    folded,
    is_single,
    unpacked_word,
)

__all__ = [
    "EmailMessage",
    "Field",
    "MIMEApplication",
    "MIMEBase",
    "MIMEMultipart",
    "MIMENonMultipart",
    "MIMEText",
    "Message",
    "NO_BODY",
    "PART_LIST",
    "RAW_BODY",
    "TEXT_BODY",
    "Writer",
    "checked_name",
    "encode_7or8bit",
    "encode_base64",
    "encode_noop",
    "recoded_kind",
    "rewritten_type",
    "sent_bytes",
]

NO_BODY = 0
TEXT_BODY = 1
RAW_BODY = 2
PART_LIST = 3


def checked_name(name: str) -> None:
    good = name != ""
    for letter in name:
        good = good and "!" <= letter <= "~" and letter != ":"
    if not good:
        raise ValueError(f"Header field name contains invalid characters: {name!r}")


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
    preamble: str | None
    epilogue: str | None

    def __init__(self) -> None:
        self._modern: bool = False
        self._fields: list[Field] = []
        self._state: int = NO_BODY
        self._body: str = ""
        self._raw: bytes = b""
        self._parts: list[Message] = []
        self.preamble = None
        self.epilogue = None
        self._spare: str = spare_boundary()

    def as_string(self, unixfrom: bool = False, maxheaderlen: int | None = None) -> str:
        width = (HEADER_WIDTH if self._modern else 0) if maxheaderlen is None else maxheaderlen
        writer = Writer(False, self._modern, False)
        writer.message(self, width, unixfrom)
        return writer.taken().decode("utf-8")

    def __str__(self) -> str:
        writer = Writer(False, self._modern, self._modern)
        writer.message(self, HEADER_WIDTH if self._modern else 0, False)
        return writer.taken().decode("utf-8")

    def as_bytes(self, unixfrom: bool = False) -> bytes:
        writer = Writer(True, self._modern, False)
        writer.message(self, HEADER_WIDTH, unixfrom)
        return writer.taken()

    def __bytes__(self) -> bytes:
        return self.as_bytes()

    def is_multipart(self) -> bool:
        return self._state == PART_LIST

    def attach(self: inout[Self], payload: own[Message]) -> None:
        if self._state == TEXT_BODY or self._state == RAW_BODY:
            raise TypeError("Attach is not valid on a message with a non-multipart payload")
        self._state = PART_LIST
        self._parts.append(payload)

    def get_payload(self, i: int | None = None, decode: bool = False) -> str:
        if self._state == PART_LIST or i is not None:
            raise NotImplementedError("typethon gives the parts of a message one by one; write `get_payload(0)`")
        if self._state == NO_BODY:
            raise NotImplementedError("the message has no payload yet; call `set_payload` or `set_content` first")
        if self._state == TEXT_BODY:
            return self._body
        charset = self.get_content_charset()
        return self._raw.decode("ascii" if charset is None else charset, "replace")

    def get_payload__1(self, i: int, decode: bool = False) -> borrow[Message]:
        if self._state != PART_LIST:
            raise TypeError(f"Expected list, got <class '{'NoneType' if self._state == NO_BODY else 'str'}'>")
        if decode:
            raise NotImplementedError("a message of several parts has no bytes; leave out `decode=True`")
        return self._parts[i]

    def get_payload__decode(self, i: int | None = None, decode: bool = True) -> bytes | None:
        if not decode:
            raise NotImplementedError("leave out `decode=False`: `get_payload()` gives the text")
        if self._state == PART_LIST or self._state == NO_BODY:
            return None
        return self._decoded()

    @inner
    def _payload_bytes(self) -> bytes:
        return self._raw if self._state == RAW_BODY else escaped_bytes(self._body)

    @inner
    def _decoded(self) -> bytes:
        given = self.get("content-transfer-encoding")
        coding = "" if given is None else given.strip().lower()
        data = self._payload_bytes()
        if coding == "quoted-printable":
            return unquoted_printable(data)
        if coding == "base64":
            return unpacked_word("".join(data.decode("latin-1").split()))
        if coding in ("x-uuencode", "uuencode", "uue", "x-uue"):
            raise NotImplementedError("typethon has no uuencode; send the part as base64")
        return data

    @inner
    def _keep(self: inout[Self], payload: str | bytes) -> None:
        self._parts = []
        self._body = ""
        self._raw = b""
        if isinstance(payload, str):
            self._state = TEXT_BODY
            self._body = payload
        elif payload.isascii():
            self._state = TEXT_BODY
            self._body = payload.decode("ascii")
        else:
            self._state = RAW_BODY
            self._raw = payload

    def set_payload(self: inout[Self], payload: str | bytes, charset: str | None = None) -> None:
        if charset is None:
            self._keep(payload)
            return
        name = charset_name(charset)
        data = payload.encode(name) if isinstance(payload, str) else payload
        self._keep(data)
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
        if self._state != NO_BODY:
            text = self._body
            data = self._raw if self._state == RAW_BODY else text.encode("ascii" if text.isascii() else name)
            coded = coded_body(data, kind)
            self._keep(coded)
        self.add_header("Content-Transfer-Encoding", "base64" if kind == BASE64 else "quoted-printable")

    @inner
    def _find(self, name: str) -> int:
        wanted = name.lower()
        for at in range(len(self._fields)):
            if self._fields[at].name.lower() == wanted:
                return at
        return -1

    @inner
    def _made(self, name: str, val: str | Header) -> Field:
        checked_name(name)
        if self._modern:
            text = val if isinstance(val, str) else str(val)
            if len(text.splitlines()) > 1:
                raise ValueError("Header values may not contain linefeed or carriage return characters")
            return Field(name, text, None, True)
        if isinstance(val, Header):
            return Field(name, str(val), val._copied(), False)
        return Field(name, val, None, False)

    def __setitem__(self: inout[Self], name: str, val: str | Header) -> None:
        if self._modern and is_single(name) and self._find(name) >= 0:
            raise ValueError(f"There may be at most 1 {name} headers in a message")
        field = self._made(name, val)
        self._fields.append(field)

    def __delitem__(self: inout[Self], name: str) -> None:
        at = self._find(name)
        while at >= 0:
            del self._fields[at]
            at = self._find(name)

    def __getitem__(self, name: str) -> str | None:
        return self.get(name)

    def __contains__(self, name: str) -> bool:
        return self._find(name) >= 0

    def __len__(self) -> int:
        return len(self._fields)

    def __iter__(self) -> Iterator[str]:
        for field in self._fields:
            yield field.name

    def keys(self) -> list[str]:
        return [field.name for field in self._fields]

    def values(self) -> list[str]:
        return [field.value for field in self._fields]

    def items(self) -> list[tuple[str, str]]:
        return [(field.name, field.value) for field in self._fields]

    def get(self, name: str) -> str | None:
        at = self._find(name)
        if at < 0:
            return None
        return self._fields[at].value

    def get__2[D](self, name: str, failobj: own[D]) -> str | D:
        at = self._find(name)
        if at < 0:
            return failobj
        return self._fields[at].value

    def get_all(self, name: str, failobj: list[str] | None = None) -> list[str] | None:
        wanted = name.lower()
        found = [field.value for field in self._fields if field.name.lower() == wanted]
        if len(found) > 0:
            return found
        return None if failobj is None else list(failobj)

    def get_all__2(self, name: str, failobj: list[str]) -> list[str]:
        found = self.get_all(name)
        return list(failobj) if found is None else found

    def add_header(
        self: inout[Self], _name: str, _value: str | None, **_params: str | tuple[str, str, str] | None
    ) -> None:
        self[_name] = header_value(_value, _params)

    def replace_header(self: inout[Self], _name: str, _value: str | Header) -> None:
        at = self._find(_name)
        if at < 0:
            raise KeyError(_name.lower())
        name = self._fields[at].name
        field = self._made(name, _value)
        self._fields[at] = field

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

    @inner
    def _options(self, header: str) -> list[Option]:
        value = self.get(header)
        if value is None:
            return []
        return header_options(value)

    def get_param(self, param: str, failobj: str | None = None, header: str = "content-type") -> str | None:
        wanted = param.lower()
        for option in self._options(header):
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
        if self._state == NO_BODY:
            raise AttributeError("'NoneType' object has no attribute 'decode'")
        charset = self.get_param("charset")
        return self._decoded().decode("ascii" if charset is None else charset, "replace")

    def is_attachment(self) -> bool:
        return self.get_content_disposition() == "attachment"


class EmailMessage(Message):
    def __init__(self) -> None:
        super().__init__()
        self._modern = True

    def clear(self: inout[Self]) -> None:
        self._fields = []
        self._drop_payload()

    @inner
    def _drop_payload(self: inout[Self]) -> None:
        self._state = NO_BODY
        self._body = ""
        self._raw = b""
        self._parts = []

    def clear_content(self: inout[Self]) -> None:
        self._take_content_fields()
        self._drop_payload()

    @inner
    def _take_content_fields(self: inout[Self]) -> list[Field]:
        taken: list[Field] = []
        at = 0
        while at < len(self._fields):
            if self._fields[at].name.lower().startswith("content-"):
                field = self._fields.pop(at)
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
        self._start_content("text", subtype)
        self._keep(payload)
        self.set_param("charset", name, replace=True)
        self["Content-Transfer-Encoding"] = coding
        self._finish_content(disposition, filename, cid, params)

    def set_content__maintype(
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
        self._start_content(maintype, subtype)
        self._keep(payload)
        self["Content-Transfer-Encoding"] = cte
        self._finish_content(disposition, filename, cid, params)

    @inner
    def _start_content(self: inout[Self], maintype: str, subtype: str) -> None:
        if self.get_content_maintype() == "multipart":
            raise TypeError("set_content not valid on multipart")
        self.clear_content()
        self["Content-Type"] = f"{maintype}/{subtype}"

    def _finish_content(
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

    @inner
    def _make_multipart(self: inout[Self], subtype: str, barred: str, boundary: str | None) -> None:
        if self.get_content_maintype() == "multipart":
            now = self.get_content_subtype()
            if now == subtype or now in barred.split():
                raise ValueError(f"Cannot convert {now} to {subtype}")
        part = EmailMessage()
        part._fields = self._take_content_fields()
        filled = len(part._fields) > 0
        part._state = self._state
        part._body = self._body
        part._raw = self._raw
        while len(self._parts) > 0:
            held = self._parts.pop(0)
            part._parts.append(held)
        self._drop_payload()
        self._state = PART_LIST
        if filled:
            self._parts.append(part)
        self["Content-Type"] = "multipart/" + subtype
        if boundary is not None:
            self.set_param("boundary", boundary)

    def make_related(self: inout[Self], boundary: str | None = None) -> None:
        self._make_multipart("related", "alternative mixed", boundary)

    def make_alternative(self: inout[Self], boundary: str | None = None) -> None:
        self._make_multipart("alternative", "mixed", boundary)

    def make_mixed(self: inout[Self], boundary: str | None = None) -> None:
        self._make_multipart("mixed", "", boundary)

    @inner
    def _add_part(self: inout[Self], subtype: str, barred: str, part: own[Message], disposition: str) -> None:
        if self.get_content_type() != "multipart/" + subtype:
            self._make_multipart(subtype, barred, None)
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
        part = EmailMessage()
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self._add_part("alternative", "mixed", part, "")

    def add_alternative__maintype(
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
        part = EmailMessage()
        part.set_content__maintype(string, maintype, subtype, cte, disposition, filename, cid, params)
        self._add_part("alternative", "mixed", part, "")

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
        part = EmailMessage()
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self._add_part("related", "alternative mixed", part, "inline")

    def add_related__maintype(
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
        part = EmailMessage()
        part.set_content__maintype(string, maintype, subtype, cte, disposition, filename, cid, params)
        self._add_part("related", "alternative mixed", part, "inline")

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
        part = EmailMessage()
        part.set_content(string, subtype, charset, cte, disposition, filename, cid, params)
        self._add_part("mixed", "", part, "attachment")

    def add_attachment__maintype(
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
        part = EmailMessage()
        part.set_content__maintype(string, maintype, subtype, cte, disposition, filename, cid, params)
        self._add_part("mixed", "", part, "attachment")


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
        if has_bare_line(text):
            raise HeaderWriteError(f"folded header contains newline: {text!r}")
        self.out.append(text.encode("ascii" if self.binary and not self.wide else "utf-8"))

    def message(self: inout[Self], msg: Message, width: int, unixfrom: bool) -> None:
        if unixfrom:
            raise NotImplementedError("typethon writes a message without its `From ` line; leave `unixfrom` out")
        coding = ""
        boundary = ""
        added = ""
        if msg.get_content_maintype() == "multipart" and (msg._state == PART_LIST or msg._state == NO_BODY):
            given = msg.get_boundary()
            boundary = "" if given is None else given
            added = msg._spare if boundary == "" else ""
        elif msg._state == RAW_BODY and not self.binary and msg.get_param("charset") is not None:
            coding = recoded_kind(msg)
        self.headers(msg, width, coding, added)
        self.write("\n")
        self.payload(msg, width, coding, boundary + added)

    def headers(self: inout[Self], msg: Message, width: int, coding: str, boundary: str) -> None:
        hidden = self.sending and b"\n" not in self.out
        for field in msg._fields:
            name = field.name.lower()
            if name == "content-type" and (boundary != "" or coding != ""):
                value = rewritten_type(msg, field.value, boundary)
                self.put(Field(field.name, value, None, field.modern), width)
            elif name == "content-transfer-encoding" and coding != "":
                self.put(Field(field.name, coding, None, field.modern), width)
            elif not hidden or name not in ("bcc", "resent-bcc"):
                self.put(field, width)
        if coding != "" and "Content-Transfer-Encoding" not in msg:
            self.put(Field("Content-Transfer-Encoding", coding, None, msg._modern), width)

    def payload(self: inout[Self], msg: Message, width: int, coding: str, boundary: str) -> None:
        if boundary != "":
            self.multipart(msg, 0 if msg.get_content_subtype() == "signed" else width, boundary)
        elif msg._state == PART_LIST:
            if msg.get_content_maintype() != "message":
                raise TypeError("string payload expected: <class 'list'>")
            self.message(msg._parts[0], width, False)
        elif msg._state == TEXT_BODY:
            if msg.get_content_maintype() in ("message", "multipart"):
                self.write(msg._body)
            else:
                self.lines(msg._body)
        elif msg._state == RAW_BODY:
            self.raw(msg, coding)

    def raw(self: inout[Self], msg: Message, coding: str) -> None:
        if self.binary:
            text = msg._raw.decode("latin-1")
            self.out.append(one_ended(with_marked_from(text) if self.marks else text).encode("latin-1"))
        elif coding == "base64" or coding == "quoted-printable":
            self.lines(coded_body(msg._raw, BASE64 if coding == "base64" else QUOTED))
        else:
            self.lines(msg.get_payload())

    def multipart(self: inout[Self], msg: Message, width: int, boundary: str) -> None:
        preamble = msg.preamble
        if preamble is not None:
            self.lines(preamble)
            self.write("\n")
        self.write(f"--{boundary}\n")
        for at in range(len(msg._parts)):
            if at > 0:
                self.write(f"\n--{boundary}\n")
            self.message(msg._parts[at], width, False)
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
    if wide and not msg._modern:
        raise TypeError("'utf8' is an invalid keyword argument for Compat32")
    writer = Writer(True, msg._modern, wide)
    writer.sending = True
    writer.marks = not wide
    writer.message(msg, HEADER_WIDTH, False)
    return writer.taken().replace(b"\n", b"\r\n")


def encode_base64(msg: inout[Message]) -> None:
    text = base64_body(msg._decoded())
    msg._keep(text)
    msg["Content-Transfer-Encoding"] = "base64"


def encode_7or8bit(msg: inout[Message]) -> None:
    empty = msg._state == NO_BODY or msg._state == PART_LIST
    plain = empty or msg._decoded().isascii()
    msg["Content-Transfer-Encoding"] = "7bit" if plain else "8bit"


def encode_noop(msg: Message) -> None:
    return None


class MIMEBase(Message):
    def __init__(self, _maintype: str, _subtype: str, **_params: str | tuple[str, str, str] | None) -> None:
        super().__init__()
        self["Content-Type"] = header_value(f"{_maintype}/{_subtype}", _params)
        self["MIME-Version"] = "1.0"


class MIMENonMultipart(MIMEBase):
    def attach(self: inout[Self], payload: own[Message]) -> None:
        raise MultipartConversionError("Cannot attach additional subparts to non-multipart/*")


class MIMEText(MIMENonMultipart):
    def __init__(self, _text: str, _subtype: str = "plain", _charset: str | None = None) -> None:
        charset = ("us-ascii" if _text.isascii() else "utf-8") if _charset is None else _charset
        super().__init__("text", _subtype, charset=charset)
        self.set_payload(_text, charset)


class MIMEApplication(MIMENonMultipart):
    def __init__(
        self, _data: str | bytes, _subtype: str = "octet-stream", **_params: str | tuple[str, str, str] | None
    ) -> None:
        super().__init__("application", _subtype, **_params)
        self.set_payload(_data)
        text = base64_body(self._decoded())
        self._keep(text)
        self["Content-Transfer-Encoding"] = "base64"


class MIMEMultipart(MIMEBase):
    def __init__(
        self, _subtype: str = "mixed", boundary: str | None = None, **_params: str | tuple[str, str, str] | None
    ) -> None:
        super().__init__("multipart", _subtype, **_params)
        self._state = PART_LIST
        if boundary:
            self.set_boundary(boundary)
