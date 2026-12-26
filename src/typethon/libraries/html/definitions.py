from __future__ import annotations

from typing import ClassVar, Final, Self

from typethon import inout, own

PYTHON: Final = 311
ENTITY_TABLE: Final = ""
C1_TEXTS: Final = ""
SPACES: Final = "\t\n\r\f "
DIGITS: Final = "0123456789"
HEX_DIGITS: Final = "0123456789abcdefABCDEF"
LETTERS: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
REPLACEMENT: Final = "\ufffd"
LONGEST_NAME: Final = 32


def entity_table() -> dict[str, str]:
    table: dict[str, str] = {}
    parts = ENTITY_TABLE.split("\x00")
    for k in range(0, len(parts) - 1, 2):
        table[parts[k]] = parts[k + 1]
    return table


ENTITIES: dict[str, str] = entity_table()


def escape(s: str, quote: bool = True) -> str:
    text = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if quote:
        text = text.replace('"', "&quot;").replace("'", "&#x27;")
    return text


def unescape(s: str) -> str:
    if "&" not in s:
        return s
    return replaced_references(s, False)


def unescape_attribute(s: str) -> str:
    if "&" not in s:
        return s
    return replaced_references(s, PYTHON >= 313)


def replaced_references(s: str, in_attribute: bool) -> str:
    parts: list[str] = []
    start = 0
    amp = s.find("&")
    while amp >= 0:
        first = amp + 1
        end = attribute_reference_stop(s, first) if in_attribute else reference_stop(s, first)
        if end > first:
            parts.append(s[start:amp])
            ref = s[first:end]
            parts.append(attribute_reference_text(ref) if in_attribute else reference_text(ref))
            start = end
        amp = s.find("&", end)
    parts.append(s[start:])
    return "".join(parts)


def run_stop(text: str, at: int, chars: str) -> int:
    end = at
    while end < len(text) and text[end] in chars:
        end += 1
    return end


def run_stop_before(text: str, at: int, limit: int, chars: str) -> int:
    end = at
    while end < limit and text[end] not in chars:
        end += 1
    return end


def number_stop(text: str, at: int) -> int:
    if text.startswith(("#x", "#X"), at):
        end = run_stop(text, at + 2, HEX_DIGITS)
        return end if end > at + 2 else at
    end = run_stop(text, at + 1, DIGITS)
    return end if end > at + 1 else at


def reference_stop(text: str, at: int) -> int:
    if text.startswith("#", at):
        end = number_stop(text, at)
    else:
        end = run_stop_before(text, at, min(len(text), at + LONGEST_NAME), "\t\n\f <&#;")
    return end + 1 if end > at and text.startswith(";", end) else end


def attribute_reference_stop(text: str, at: int) -> int:
    if text.startswith("#", at):
        end = number_stop(text, at)
    elif starts_letter(text, at):
        end = run_stop(text, at, LETTERS + DIGITS)
    else:
        end = at
    return end + 1 if end > at and text.startswith((";", "="), end) else end


def reference_text(ref: str) -> str:
    if ref.startswith("#"):
        return numeric_text(ref)
    if ref in ENTITIES:
        return ENTITIES[ref]
    for x in range(len(ref) - 1, 1, -1):
        known = ref[:x]
        if known in ENTITIES:
            return ENTITIES[known] + ref[x:]
    return "&" + ref


def attribute_reference_text(ref: str) -> str:
    if ref.startswith("#"):
        return unescape("&" + ref)
    if ref in ENTITIES:
        return ENTITIES[ref]
    return "&" + ref


def numeric_text(ref: str) -> str:
    hexadecimal = ref.startswith(("#x", "#X"))
    digits = ref[2 if hexadecimal else 1 :].rstrip(";").lstrip("0")
    if digits == "" or len(digits) > 8:
        return REPLACEMENT
    num = int(digits, 16) if hexadecimal else int(digits)
    if num == 0x0D:
        return "\r"
    if 0x80 <= num <= 0x9F:
        return C1_TEXTS[num - 0x80]
    if 0xD800 <= num <= 0xDFFF or num > 0x10FFFF:
        return REPLACEMENT
    return "" if is_invalid(num) else chr(num)


def is_invalid(num: int) -> bool:
    if num < 0x20:
        return num not in (0x09, 0x0A, 0x0C)
    return num == 0x7F or 0xFDD0 <= num <= 0xFDEF or num % 0x10000 >= 0xFFFE


def starts_letter(text: str, at: int) -> bool:
    return at < len(text) and text[at] in LETTERS


def tag_name_stop(text: str, at: int) -> int:
    return run_stop_before(text, at, len(text), "\t\n\r\f />")


def gap_stop(text: str, at: int) -> int:
    end = run_stop(text, at, SPACES)
    while text.startswith("/", end) and not text.startswith(">", end + 1):
        end = run_stop(text, end + 1, SPACES)
    return end


def attribute_name_stop(text: str, at: int) -> int:
    if at >= len(text) or text[at] in "\t\n\r\f />" or text[at - 1] not in "'\"\t\n\r\f /":
        return at
    return run_stop_before(text, at + 1, len(text), "\t\n\r\f /=>")


def attribute_value(text: str, at: int) -> tuple[int, int, int]:
    equals = run_stop(text, at, SPACES)
    if not text.startswith("=", equals):
        return -1, -1, at
    start = run_stop(text, equals + 1, SPACES)
    if not text.startswith(("'", '"'), start):
        end = run_stop_before(text, start, len(text), "\t\n\r\f >")
        return start, end, end
    closing = text.find(text[start], start + 1)
    if closing >= 0:
        return start + 1, closing, closing + 1
    if start > equals + 1:
        return start - 1, start - 1, start - 1
    return -1, -1, at


def whole_tag_stop(text: str, at: int) -> int:
    k = run_stop(text, tag_name_stop(text, at), "\t\n\r\f /")
    end = attribute_name_stop(text, k)
    while end > k:
        _, _, after = attribute_value(text, end)
        k = run_stop(text, after, "\t\n\r\f /")
        end = attribute_name_stop(text, k)
    return k + 1 if text.startswith(">", k) else -1


def closing_tag(text: str, at: int, elem: str) -> int:
    found = text.find("</", at)
    while found >= 0:
        end = found + 2 + len(elem)
        if end < len(text) and text[end] in "\t\n\r\f />" and text[found + 2 : end].lower() == elem:
            return found
        found = text.find("</", found + 2)
    return -1


def comment_abrupt_close(text: str, at: int) -> tuple[int, int]:
    if text.startswith(">", at):
        return at, at + 1
    if text.startswith("->", at):
        return at, at + 2
    return -1, -1


def comment_full_close(text: str, at: int) -> tuple[int, int]:
    found = text.find("--", at)
    while found >= 0:
        if text.startswith("-->", found):
            return found, found + 3
        if text.startswith("--!>", found):
            return found, found + 4
        found = text.find("--", found + 1)
    return -1, -1


def comment_close(text: str, at: int) -> tuple[int, int]:
    if PYTHON < 313:
        first = comment_full_close(text, at)
        return first if first[0] >= 0 else comment_abrupt_close(text, at)
    abrupt = comment_abrupt_close(text, at)
    return abrupt if abrupt[0] >= 0 else comment_full_close(text, at)


def markup_kind(text: str, at: int) -> str:
    if starts_letter(text, at + 1):
        return "tag"
    for start in ("</", "<!--", "<?", "<!"):
        if text.startswith(start, at):
            return start
    return "<"


def entity_name_stop(text: str, at: int) -> int:
    if not starts_letter(text, at):
        return -1
    end = run_stop(text, at + 1, LETTERS + DIGITS + "-.")
    if end < len(text):
        return end
    end -= 1
    while end > at and text[end] not in "-.":
        end -= 1
    return end if end > at else -1


class HTMLParser:
    CDATA_CONTENT_ELEMENTS: ClassVar[tuple[str, ...]] = ("script", "style", "xmp", "iframe", "noembed", "noframes")
    RCDATA_CONTENT_ELEMENTS: ClassVar[tuple[str, ...]] = ("textarea", "title")

    def __init__(self, *, convert_charrefs: bool = True, scripting: bool = False) -> None:
        self.convert_charrefs: bool = convert_charrefs
        self.scripting: bool = scripting
        self.rawdata: str = ""
        self.lasttag: str = "???"
        self.cdata_elem: str | None = None
        self.lineno: int = 1
        self.offset: int = 0
        self._support_cdata: bool = True
        self._escapable: bool = True
        self._pending: list[str] = []
        self._pending_len: int = 0
        self._parse_threshold: int = 1
        self._HTMLParser__starttag_text: str | None = None

    def reset(self: inout[Self]) -> None:
        self.rawdata = ""
        self.lasttag = "???"
        self.cdata_elem = None
        self.lineno = 1
        self.offset = 0
        self._support_cdata = True
        self._escapable = True
        self._pending = []
        self._pending_len = 0
        self._parse_threshold = 1

    def feed(self: inout[Self], data: str) -> None:
        self._pending_len += len(data)
        self._pending.append(data)
        if self._pending_len < self._parse_threshold:
            return
        self.rawdata += "".join(self._pending)
        self._pending = []
        self._pending_len = 0
        n = len(self.rawdata)
        self.goahead(False)
        left = len(self.rawdata)
        self._parse_threshold = 1 if left < n else left

    def close(self: inout[Self]) -> None:
        if len(self._pending) > 0:
            self.rawdata += "".join(self._pending)
            self._pending = []
            self._pending_len = 0
        self.goahead(True)

    def getpos(self) -> tuple[int, int]:
        return self.lineno, self.offset

    def get_starttag_text(self) -> str | None:
        return self._HTMLParser__starttag_text

    def set_cdata_mode(self: inout[Self], elem: str, *, escapable: bool = False) -> None:
        self.cdata_elem = elem.lower()
        self._escapable = escapable

    def clear_cdata_mode(self: inout[Self]) -> None:
        self.cdata_elem = None
        self._escapable = True

    def updatepos(self: inout[Self], i: int, j: int) -> int:
        if i >= j:
            return j
        nlines = self.rawdata.count("\n", i, j)
        if nlines > 0:
            self.lineno += nlines
            self.offset = j - (self.rawdata.rindex("\n", i, j) + 1)
        else:
            self.offset += j - i
        return j

    def goahead(self: inout[Self], end: bool) -> None:
        i = 0
        n = len(self.rawdata)
        going = True
        while going and i < n:
            j = self.ttw__goahead_text_stop(i, n)
            if j < 0:
                break
            if i < j:
                self.ttw__goahead_data(i, j)
            i = self.updatepos(i, j)
            if i == n:
                break
            if self.rawdata.startswith("<", i):
                j, going = self.ttw__goahead_markup(i, n, end)
            elif self.rawdata.startswith("&#", i):
                j, going = self.ttw__goahead_charref(i, n, end)
            else:
                j, going = self.ttw__goahead_entityref(i, n, end)
            i = self.updatepos(i, j)
        if end and i < n:
            self.ttw__goahead_data(i, n)
            i = self.updatepos(i, n)
        self.rawdata = self.rawdata[i:]

    def ttw__goahead_text_stop(self, i: int, n: int) -> int:
        elem = self.cdata_elem
        if elem is not None and elem != "":
            return self.ttw__goahead_cdata_stop(i, n, elem)
        found = self.rawdata.find("<", i)
        if not self.convert_charrefs:
            stop = n if found < 0 else found
            amp = self.rawdata.find("&", i, stop)
            return stop if amp < 0 else amp
        if found >= 0:
            return found
        amppos = self.rawdata.rfind("&", max(i, n - 34))
        if amppos >= 0 and run_stop_before(self.rawdata, amppos, n, "\t\n\r\f ;") == n:
            return -1
        return n

    def ttw__goahead_cdata_stop(self, i: int, n: int, elem: str) -> int:
        if elem == "plaintext":
            return n
        found = closing_tag(self.rawdata, i, elem)
        if not self._escapable or self.convert_charrefs:
            return found
        amp = self.rawdata.find("&", i, n if found < 0 else found)
        return found if amp < 0 else amp

    def ttw__goahead_data(self: inout[Self], i: int, j: int) -> None:
        data = self.rawdata[i:j]
        if self.convert_charrefs and self._escapable:
            self.handle_data(unescape(data))
        else:
            self.handle_data(data)

    def ttw__goahead_markup(self: inout[Self], i: int, n: int, end: bool) -> tuple[int, bool]:
        kind = markup_kind(self.rawdata, i)
        if kind == "<":
            if i + 1 == n and not end:
                return i, False
            self.handle_data("<")
            return i + 1, True
        k = self.ttw__goahead_parse(kind, i)
        if k >= 0:
            return k, True
        if not end:
            return i, False
        self.ttw__goahead_unfinished(kind, i, n)
        return n, True

    def ttw__goahead_parse(self: inout[Self], kind: str, i: int) -> int:
        if kind == "tag":
            return self.parse_starttag(i)
        if kind == "</":
            return self.parse_endtag(i)
        if kind == "<!--":
            return self.parse_comment(i)
        if kind == "<?":
            return self.parse_pi(i)
        return self.parse_html_declaration(i)

    def ttw__goahead_unfinished(self: inout[Self], kind: str, i: int, n: int) -> None:
        if kind == "</":
            if i + 2 == n:
                self.handle_data("</")
            elif not starts_letter(self.rawdata, i + 2):
                rest = self.rawdata[i + 2 :]
                self.handle_comment(rest)
        elif kind == "<!--":
            self.ttw__goahead_unfinished_comment(i, n)
        elif kind == "<?":
            rest = self.rawdata[i + 2 :]
            self.handle_pi(rest)
        elif kind == "<!":
            self.ttw__goahead_unfinished_declaration(i)

    def ttw__goahead_unfinished_comment(self: inout[Self], i: int, n: int) -> None:
        j = n
        for suffix in ("--!", "--", "-"):
            if self.rawdata.endswith(suffix, i + 4):
                j -= len(suffix)
                break
        data = self.rawdata[i + 4 : j]
        self.handle_comment(data)

    def ttw__goahead_unfinished_declaration(self: inout[Self], i: int) -> None:
        if self._support_cdata and self.rawdata.startswith("<![CDATA[", i):
            section = self.rawdata[i + 3 :]
            self.unknown_decl(section)
            return
        doctype = self.rawdata[i : i + 9].lower() == "<!doctype"
        rest = self.rawdata[i + 2 :]
        if doctype:
            self.handle_decl(rest)
        else:
            self.handle_comment(rest)

    def ttw__goahead_charref(self: inout[Self], i: int, n: int, end: bool) -> tuple[int, bool]:
        stop = number_stop(self.rawdata, i + 1)
        started = stop > i + 1
        if started and stop < n and self.rawdata[stop] not in HEX_DIGITS:
            name = self.rawdata[i + 2 : stop]
            self.handle_charref(name)
            return (stop + 1 if self.rawdata.startswith(";", stop) else stop), True
        if PYTHON < 313:
            return self.ttw__goahead_old_charref(i)
        if started and end:
            rest = self.rawdata[i + 2 :]
            self.handle_charref(rest)
            return n, True
        if not started and i + 3 < n:
            self.handle_data("&#")
            return i + 2, True
        return i, False

    def ttw__goahead_old_charref(self: inout[Self], i: int) -> tuple[int, bool]:
        if self.rawdata.find(";", i) < 0:
            return i, False
        self.handle_data("&#")
        return i + 2, False

    def ttw__goahead_entityref(self: inout[Self], i: int, n: int, end: bool) -> tuple[int, bool]:
        stop = entity_name_stop(self.rawdata, i + 1)
        if stop >= 0:
            name = self.rawdata[i + 1 : stop]
            self.handle_entityref(name)
            return (stop + 1 if self.rawdata.startswith(";", stop) else stop), True
        if starts_letter(self.rawdata, i + 1):
            if PYTHON < 313:
                return (i + 1 if end and i + 2 == n else i), False
            if end:
                rest = self.rawdata[i + 1 :]
                self.handle_entityref(rest)
                return n, True
            return i, False
        if i + 1 < n:
            self.handle_data("&")
            return i + 1, True
        return i, False

    def parse_html_declaration(self: inout[Self], i: int) -> int:
        if self.rawdata.startswith("<!--", i):
            return self.parse_comment(i)
        if self._support_cdata and self.rawdata.startswith("<![CDATA[", i):
            return self.ttw__goahead_cdata_section(i)
        if PYTHON < 313 and self.rawdata.startswith("<![", i):
            return self.ttw__goahead_marked_section(i)
        if self.rawdata[i : i + 9].lower() != "<!doctype":
            return self.parse_bogus_comment(i)
        gtpos = self.rawdata.find(">", i + 9)
        if gtpos < 0:
            return -1
        decl = self.rawdata[i + 2 : gtpos]
        self.handle_decl(decl)
        return gtpos + 1

    def ttw__goahead_cdata_section(self: inout[Self], i: int) -> int:
        j = self.rawdata.find("]]>", i + 9)
        if j < 0:
            return -1
        section = self.rawdata[i + 3 : j]
        self.unknown_decl(section)
        return j + 3

    def ttw__goahead_marked_section(self: inout[Self], i: int) -> int:
        j = self.rawdata.find(">", i + 3)
        if j < 0:
            return -1
        if self.rawdata[j - 1] == "]":
            section = self.rawdata[i + 3 : j - 1]
            self.unknown_decl(section)
        else:
            data = self.rawdata[i + 2 : j]
            self.handle_comment(data)
        return j + 1

    def parse_comment(self: inout[Self], i: int, report: bool = True) -> int:
        j, after = comment_close(self.rawdata, i + 4)
        if j < 0:
            return -1
        if report:
            data = self.rawdata[i + 4 : j]
            self.handle_comment(data)
        return after

    def parse_bogus_comment(self: inout[Self], i: int, report: bool = True) -> int:
        pos = self.rawdata.find(">", i + 2)
        if pos < 0:
            return -1
        if report:
            data = self.rawdata[i + 2 : pos]
            self.handle_comment(data)
        return pos + 1

    def parse_pi(self: inout[Self], i: int) -> int:
        j = self.rawdata.find(">", i + 2)
        if j < 0:
            return -1
        data = self.rawdata[i + 2 : j]
        self.handle_pi(data)
        return j + 1

    def parse_starttag(self: inout[Self], i: int) -> int:
        self._HTMLParser__starttag_text = None
        endpos = self.check_for_whole_start_tag(i)
        if endpos < 0:
            return endpos
        self._HTMLParser__starttag_text = self.rawdata[i:endpos]
        k = tag_name_stop(self.rawdata, i + 1)
        tag = self.rawdata[i + 1 : k].lower()
        self.lasttag = tag
        attrs: list[tuple[str, str | None]] = []
        k = gap_stop(self.rawdata, k)
        stop = attribute_name_stop(self.rawdata, k)
        while stop > k:
            attrname = self.rawdata[k:stop].lower()
            start, end, after = attribute_value(self.rawdata, stop)
            if start < 0:
                attrs.append((attrname, None))
            else:
                attrs.append((attrname, unescape_attribute(self.rawdata[start:end])))
            k = gap_stop(self.rawdata, after)
            stop = attribute_name_stop(self.rawdata, k)
        if self.rawdata.startswith("/>", k):
            self.handle_startendtag(tag, attrs)
            return endpos
        self.handle_starttag(tag, attrs)
        self.ttw__goahead_enter(tag)
        return endpos

    def ttw__goahead_enter(self: inout[Self], tag: str) -> None:
        raw = tag == "plaintext" or (self.scripting and tag == "noscript")
        if raw or tag in self.CDATA_CONTENT_ELEMENTS:
            self.set_cdata_mode(tag, escapable=False)
        elif tag in self.RCDATA_CONTENT_ELEMENTS:
            self.set_cdata_mode(tag, escapable=True)

    def check_for_whole_start_tag(self, i: int) -> int:
        return whole_tag_stop(self.rawdata, i + 1)

    def parse_endtag(self: inout[Self], i: int) -> int:
        if self.rawdata.find(">", i + 2) < 0:
            return -1
        if not starts_letter(self.rawdata, i + 2):
            if self.rawdata.startswith(">", i + 2):
                return i + 3
            return self.parse_bogus_comment(i)
        j = whole_tag_stop(self.rawdata, i + 2)
        if j < 0:
            return -1
        tag = self.rawdata[i + 2 : tag_name_stop(self.rawdata, i + 2)].lower()
        self.handle_endtag(tag)
        self.clear_cdata_mode()
        return j

    def handle_startendtag(self: inout[Self], tag: str, attrs: own[list[tuple[str, str | None]]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_starttag(self: inout[Self], tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self: inout[Self], tag: str) -> None:
        pass

    def handle_charref(self: inout[Self], name: str) -> None:
        pass

    def handle_entityref(self: inout[Self], name: str) -> None:
        pass

    def handle_data(self: inout[Self], data: str) -> None:
        pass

    def handle_comment(self: inout[Self], data: str) -> None:
        pass

    def handle_decl(self: inout[Self], decl: str) -> None:
        pass

    def handle_pi(self: inout[Self], data: str) -> None:
        pass

    def unknown_decl(self: inout[Self], data: str) -> None:
        pass


__all__ = ["HTMLParser", "escape", "unescape"]
