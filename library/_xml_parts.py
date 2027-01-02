from typing import Final, NoReturn, Self

from typethon import inout
from _xml_names import in_name, starts_name

__all__ = [
    "AMPLIFIED",
    "AMPLIFIED_FROM",
    "AMPLIFIED_MOST",
    "Attribute",
    "BINARY",
    "DUPLICATE",
    "INVALID",
    "NO_ELEMENT",
    "PREDEFINED",
    "ParseError",
    "Prolog",
    "Tag",
    "UNBOUND",
    "UNCLOSED",
    "UNDEFINED",
    "XML_SPACE",
    "binding_problem",
    "check_epilogue",
    "closing_end",
    "comment_end",
    "document_text",
    "escaped_html_value",
    "escaped_text",
    "escaped_value",
    "fail",
    "fail_saying",
    "mark_width",
    "numbered",
    "one_line_end",
    "other_instruction_end",
    "read_prolog",
    "read_tag",
    "reference_end",
    "run_end",
    "section_end",
    "section_start",
]

DIGITS: Final = "0123456789"
HEX_DIGITS: Final = "0123456789abcdefABCDEF"
SPACES: Final = " \t\n"
NO_ELEMENT: Final = 3
INVALID: Final = 4
UNCLOSED: Final = 5
DUPLICATE: Final = 8
PARAMETER: Final = 10
UNDEFINED: Final = 11
BAD_NUMBER: Final = 14
BINARY: Final = 15
OUTSIDE: Final = 16
MISPLACED: Final = 17
UNCLOSED_CDATA: Final = 20
UNDECLARED: Final = 28
BAD_DECLARATION: Final = 30
PUBLIC_ID: Final = 32
RESERVED_XML: Final = 38
RESERVED_XMLNS: Final = 39
RESERVED_NAME: Final = 40
AMPLIFIED: Final = 43
AMPLIFIED_FROM: Final = 8388608
AMPLIFIED_MOST: Final = 100
XML_SPACE: Final = "http://www.w3.org/XML/1998/namespace"
XMLNS_SPACE: Final = "http://www.w3.org/2000/xmlns/"
SYNTAX: Final = 2
JUNK: Final = 9
MISMATCHED: Final = 7
UNBOUND: Final = 27
MESSAGES: dict[int, str] = {
    2: "syntax error",
    3: "no element found",
    4: "not well-formed (invalid token)",
    5: "unclosed token",
    7: "mismatched tag",
    8: "duplicate attribute",
    9: "junk after document element",
    10: "illegal parameter entity reference",
    11: "undefined entity",
    14: "reference to invalid character number",
    15: "reference to binary entity",
    16: "reference to external entity in attribute",
    17: "XML or text declaration not at start of entity",
    19: "encoding specified in XML declaration is incorrect",
    20: "unclosed CDATA section",
    27: "unbound prefix",
    28: "must not undeclare prefix",
    30: "XML declaration not well-formed",
    32: "illegal character(s) in public id",
    38: "reserved prefix (xml) must not be undeclared or bound to another namespace name",
    39: "reserved prefix (xmlns) must not be declared or undeclared",
    40: "prefix must not be bound to one of the reserved namespace names",
    43: "limit on input amplification factor (from DTD and entities) breached",
}
NAMED: Final = "(name)"
PREFIXED: Final = "(prefixed name)"
COUNTED: Final = "(counted name)"
WORD: Final = "(word)"
LITERAL: Final = "(literal)"
REFERENCE: Final = "(reference)"
ELEMENT: Final = "(element)"
SKIPPED: Final = "(skipped)"
DECLARED: Final = "<?xml"
PUBLIC_MARKS: Final = "\n -'()+,./:=?;!*#@$_%"
STEPS: dict[str, dict[str, str]] = {
    "doctype": {NAMED: "typed", PREFIXED: "typed"},
    "typed": {"[": "subset", ">": "end", "SYSTEM": "type system", "PUBLIC": "type public"},
    "type public": {LITERAL: "type system"},
    "type system": {LITERAL: "type found"},
    "type found": {"[": "subset", ">": "end"},
    "subset": {
        SKIPPED: "subset",
        REFERENCE: "subset",
        "]": "subset read",
        "<!ENTITY": "entity",
        "<!ELEMENT": "element",
        "<!NOTATION": "notation",
        "<!ATTLIST": "attributes",
    },
    "subset read": {">": "end"},
    "close": {">": "subset"},
    "entity": {"%": "parameter", NAMED: "entity named"},
    "entity named": {LITERAL: "close", "SYSTEM": "entity system", "PUBLIC": "entity public"},
    "entity public": {LITERAL: "entity system"},
    "entity system": {LITERAL: "entity found"},
    "entity found": {">": "subset", "NDATA": "entity data"},
    "entity data": {NAMED: "close"},
    "parameter": {NAMED: "parameter named"},
    "parameter named": {LITERAL: "close", "SYSTEM": "parameter system", "PUBLIC": "parameter public"},
    "parameter public": {LITERAL: "parameter system"},
    "parameter system": {LITERAL: "close"},
    "notation": {NAMED: "notation named"},
    "notation named": {"SYSTEM": "parameter system", "PUBLIC": "notation public"},
    "notation public": {LITERAL: "notation found"},
    "notation found": {LITERAL: "close", ">": "subset"},
    "element": {NAMED: "element named", PREFIXED: "element named"},
    "element named": {"EMPTY": "close", "ANY": "close", "(": "model"},
    "model": {"#PCDATA": "mixed", "(": "item", NAMED: "after", PREFIXED: "after", COUNTED: "after"},
    "mixed": {")": "close", ")*": "close", "|": "mixed item"},
    "mixed item": {NAMED: "mixed after", PREFIXED: "mixed after"},
    "mixed after": {")*": "close", "|": "mixed item"},
    "item": {"(": "item", NAMED: "after", PREFIXED: "after", COUNTED: "after"},
    "after": {")": "after", ")*": "after", ")?": "after", ")+": "after", ",": "item", "|": "item"},
}
PREDEFINED: dict[str, str] = {"amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'"}

UTF8_NAMES: Final = ("", "utf-8", "utf8")


class ParseError(SyntaxError):
    msg: str
    code: int
    position: tuple[int, int]

    def __init__(self, msg: str, code: int, position: tuple[int, int]) -> None:
        super().__init__(msg)
        self.msg = msg
        self.code = code
        self.position = position


def fail_saying(text: str, at: int, code: int, what: str) -> NoReturn:
    before = text[:at]
    line = before.count("\n") + 1
    column = at - (before.rfind("\n") + 1)
    raise ParseError(f"{what}: line {line}, column {column}", code, (line, column))


def fail(text: str, at: int, code: int) -> NoReturn:
    fail_saying(text, at, code, MESSAGES[code])


def is_bad_code(code: int) -> bool:
    if code < 32:
        return code != 9 and code != 10
    return (0xD800 <= code and code <= 0xDFFF) or code == 0xFFFE or code == 0xFFFF


def is_bad(ch: str) -> bool:
    return is_bad_code(ord(ch))


def check_characters(text: str, start: int, end: int) -> None:
    for i in range(start, end):
        if is_bad(text[i]):
            fail(text, i, INVALID)


def name_end(text: str, at: int, start: int) -> int:
    if at >= len(text):
        fail(text, start, UNCLOSED)
    if not starts_name(text[at]):
        fail(text, at, INVALID)
    end = at + 1
    while end < len(text) and in_name(text[end]):
        end += 1
    return end


def qualified_end(text: str, at: int, start: int) -> int:
    end = name_end(text, at, start)
    if end < len(text) and text[end] == ":":
        return name_end(text, end + 1, start)
    return end


def spaces_end(text: str, at: int) -> int:
    end = at
    while end < len(text) and text[end] in SPACES:
        end += 1
    return end


def next_part(text: str, at: int, start: int) -> int:
    end = spaces_end(text, at)
    if end >= len(text):
        fail(text, start, UNCLOSED)
    return end


def required(text: str, at: int, start: int, wanted: str) -> None:
    if at >= len(text):
        fail(text, start, UNCLOSED)
    if text[at] != wanted:
        fail(text, at, INVALID)


def number_end(text: str, at: int, start: int) -> int:
    hexadecimal = text.startswith("x", at)
    first = at + 1 if hexadecimal else at
    end = first
    while end < len(text) and text[end] in (HEX_DIGITS if hexadecimal else DIGITS):
        end += 1
    if end < len(text) and end == first:
        fail(text, end, INVALID)
    return end


def reference_end(text: str, amp: int, start: int) -> int:
    if text.startswith("#", amp + 1):
        end = number_end(text, amp + 2, start)
    else:
        end = name_end(text, amp + 1, start)
    required(text, end, start, ";")
    return end + 1


def value_end(text: str, at: int, quote: str, start: int) -> int:
    end = at
    while end < len(text) and text[end] != quote:
        if text[end] == "&":
            end = reference_end(text, end, start)
            continue
        if text[end] == "<" or is_bad(text[end]):
            fail(text, end, INVALID)
        end += 1
    if end >= len(text):
        fail(text, start, UNCLOSED)
    return end


class Attribute:
    def __init__(self, name: str, value: str, at: int, value_at: int) -> None:
        self.name: str = name
        self.value: str = value
        self.at: int = at
        self.value_at: int = value_at


class Tag:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.attributes: list[Attribute] = []
        self.empty: bool = False
        self.end: int = 0


def read_attribute(text: str, at: int, start: int) -> Attribute:
    end = qualified_end(text, at, start)
    equals = next_part(text, end, start)
    required(text, equals, start, "=")
    quote_at = next_part(text, equals + 1, start)
    if text[quote_at] not in "\"'":
        fail(text, quote_at, INVALID)
    close = value_end(text, quote_at + 1, text[quote_at], start)
    return Attribute(text[at:end], text[quote_at + 1 : close], at, quote_at + 1)


def read_tag(text: str, start: int) -> Tag:
    at = qualified_end(text, start + 1, start)
    tag = Tag(text[start + 1 : at])
    while True:
        part = next_part(text, at, start)
        if text[part] == ">":
            tag.end = part + 1
            return tag
        if text[part] == "/":
            required(text, part + 1, start, ">")
            tag.empty = True
            tag.end = part + 2
            return tag
        if part == at:
            fail(text, part, INVALID)
        found = read_attribute(text, part, start)
        at = found.value_at + len(found.value) + 1
        tag.attributes.append(found)


def closing_end(text: str, start: int, name: str) -> int:
    end = name_end(text, start + 2, start)
    while end < len(text) and (text[end] == ":" or in_name(text[end])):
        end += 1
    close = next_part(text, end, start)
    required(text, close, start, ">")
    if text[start + 2 : end] != name:
        fail(text, start + 2, MISMATCHED)
    return close + 1


def comment_end(text: str, start: int) -> int:
    required(text, start + 3, start, "-")
    dashes = text.find("--", start + 4)
    check_characters(text, start + 4, dashes if dashes >= 0 else len(text))
    if dashes < 0:
        fail(text, start, UNCLOSED)
    required(text, dashes + 2, start, ">")
    return dashes + 3


def instruction_end(text: str, start: int) -> int:
    end = name_end(text, start + 2, start)
    if end >= len(text):
        fail(text, start, UNCLOSED)
    if text[end] not in " \t\n?":
        fail(text, end, INVALID)
    target = text[start + 2 : end]
    if target != "xml" and target.lower() == "xml":
        fail(text, end, INVALID)
    if text[end] == "?":
        required(text, end + 1, start, ">")
    close = text.find("?>", end)
    check_characters(text, end, close if close >= 0 else len(text))
    if close < 0:
        fail(text, start, UNCLOSED)
    return close + 2


def is_declaration(text: str, start: int) -> bool:
    return text.startswith("<?xml", start) and start + 5 < len(text) and text[start + 5] in " \t\n?"


def other_instruction_end(text: str, start: int) -> int:
    end = instruction_end(text, start)
    if is_declaration(text, start):
        fail(text, start, MISPLACED)
    return end


def section_start(text: str, start: int) -> int:
    mark = "CDATA["
    for i in range(len(mark)):
        required(text, start + 3 + i, start, mark[i])
    return start + 9


def section_end(text: str, first: int) -> int:
    close = text.find("]]>", first)
    check_characters(text, first, close if close >= 0 else len(text))
    if close < 0:
        cut = 2 if text.endswith("]]") else 1 if text.endswith("]") else 0
        fail(text, max(first, len(text) - cut), UNCLOSED_CDATA)
    return close


def run_end(text: str, start: int) -> int:
    end = start
    while end < len(text):
        ch = text[end]
        if ch == "<" or ch == "&":
            return end
        if is_bad(ch) or (ch == ">" and end - start >= 2 and text[end - 2 : end] == "]]"):
            fail(text, end, INVALID)
        end += 1
    return end


def numbered(text: str, amp: int, end: int) -> str:
    hexadecimal = text.startswith("x", amp + 2)
    digits = text[amp + 3 if hexadecimal else amp + 2 : end - 1].lstrip("0")
    if digits == "" or len(digits) > 8:
        fail(text, amp, BAD_NUMBER)
    code = int(digits, 16) if hexadecimal else int(digits)
    if code > 0x10FFFF or (code != 13 and is_bad_code(code)):
        fail(text, amp, BAD_NUMBER)
    return chr(code)


class Declaration:
    def __init__(self, text: str, start: int) -> None:
        self.text: str = text
        self.at: int = start + 5
        self.end: int = instruction_end(text, start) - 2
        self.name: str = ""
        self.name_at: int = 0
        self.value: str = ""

    def refuse(self, at: int) -> NoReturn:
        fail(self.text, at, BAD_DECLARATION)

    def after_spaces(self, at: int) -> int:
        end = at
        while end < self.end and self.text[end] in SPACES:
            end += 1
        return end

    def step(self: inout[Self]) -> bool:
        first = self.after_spaces(self.at)
        if first == self.end:
            self.at = first
            return False
        if first == self.at:
            self.refuse(first)
        end = first
        while end < self.end and self.text[end] not in " \t\n=":
            end += 1
        equals = self.after_spaces(end)
        if equals == self.end or self.text[equals] != "=" or end == first:
            self.refuse(equals)
        quote = self.after_spaces(equals + 1)
        if quote == self.end or self.text[quote] not in "\"'":
            self.refuse(quote)
        close = quote + 1
        while close < self.end and (self.text[close].isascii() and in_name(self.text[close])):
            close += 1
        if close == self.end or self.text[close] != self.text[quote]:
            self.refuse(close)
        self.name = self.text[first:end]
        self.name_at = first
        self.value = self.text[quote + 1 : close]
        self.at = close + 1
        return True


def read_declaration(text: str, start: int, found: inout[Prolog]) -> None:
    held = Declaration(text, start)
    if not held.step():
        held.refuse(held.at)
    if held.name != "version":
        held.refuse(held.name_at)
    if not (held.value[:2] == "1." and held.value[2:].isdigit()):
        held.refuse(held.at - len(held.value) - 1)
    more = held.step()
    if more and held.name == "encoding":
        if held.value == "" or not (held.value[0].isascii() and held.value[0].isalpha()):
            held.refuse(held.at - len(held.value) - 1)
        more = held.step()
    if more:
        if held.name != "standalone":
            held.refuse(held.name_at)
        if held.value not in ("yes", "no"):
            held.refuse(held.at - len(held.value) - 1)
        found.standalone = held.value == "yes"
        if held.step():
            held.refuse(held.name_at)
    found.end = held.end + 2


class Prolog:
    def __init__(self) -> None:
        self.end: int = 0
        self.external: bool = False
        self.standalone: bool = False
        self.entities: dict[str, str] = {}
        self.outside: dict[str, int] = {}


def binding_problem(prefix: str, uri: str) -> int:
    if uri == "" and prefix != "":
        return UNDECLARED
    if prefix == "xmlns":
        return RESERVED_XMLNS
    if "}" in uri:
        return SYNTAX
    if (prefix == "xml") != (uri == XML_SPACE):
        return RESERVED_XML if prefix == "xml" else RESERVED_NAME
    return RESERVED_NAME if uri == XMLNS_SPACE else 0


def literal_end(text: str, at: int) -> int:
    close = text.find(text[at], at + 1)
    check_characters(text, at + 1, close if close >= 0 else len(text))
    if close < 0:
        fail(text, at, UNCLOSED)
    return followed(text, close + 1, " \t\n>%[")


def followed(text: str, at: int, wanted: str) -> int:
    if at < len(text) and text[at] not in wanted:
        fail(text, at, INVALID)
    return at


def declaration_token(text: str, at: int) -> tuple[str, int]:
    if text.startswith("-", at + 2):
        return SKIPPED, comment_end(text, at)
    if text.startswith("[", at + 2):
        return "<![", at + 3
    end = at + 2
    while end < len(text) and text[end].isascii() and (text[end].isalpha() or text[end] == "_"):
        end += 1
    if end >= len(text) or (text[end] == "%" and end + 1 >= len(text)):
        fail(text, at, UNCLOSED)
    if end == at + 2 or text[end] not in " \t\n%" or (text[end] == "%" and text[end + 1] in " \t\n%"):
        fail(text, end, INVALID)
    return text[at:end], end


def opening_token(text: str, at: int) -> tuple[str, int]:
    if at + 1 >= len(text):
        fail(text, at, UNCLOSED)
    if text[at + 1] == "!":
        return declaration_token(text, at)
    if text[at + 1] == "?":
        return DECLARED if is_declaration(text, at) else SKIPPED, instruction_end(text, at)
    if not starts_name(text[at + 1]):
        fail(text, at + 1, INVALID)
    return ELEMENT, at


def percent_token(text: str, at: int) -> tuple[str, int]:
    if text[at + 1 : at + 2] in (" ", "\t", "\n", "%"):
        return "%", at + 1
    end = name_end(text, at + 1, at)
    required(text, end, at, ";")
    return REFERENCE, end + 1


def closing_token(text: str, at: int) -> tuple[str, int]:
    if text[at] == "]":
        if text[at + 1 :] == "]":
            fail(text, at, UNCLOSED)
        return ("]]>", at + 3) if text.startswith("]]>", at) else ("]", at + 1)
    if text[at + 1 : at + 2] in ("*", "?", "+"):
        return text[at : at + 2], at + 2
    return ")", followed(text, at + 1, " \t\n,|>)")


def word_token(text: str, at: int) -> tuple[str, int]:
    if text[at] != ":" and not in_name(text[at]):
        fail(text, at, INVALID)
    kind = NAMED if starts_name(text[at]) else WORD
    end = at + 1
    while end < len(text) and (text[end] == ":" or in_name(text[end])):
        if text[end] == ":":
            named = kind == NAMED and end + 1 < len(text) and in_name(text[end + 1])
            kind = PREFIXED if named else WORD
        end += 1
    if kind != WORD and text[end : end + 1] in ("*", "?", "+"):
        return COUNTED, end + 1
    return kind, followed(text, end, " \t\n>),|[%")


def prolog_token(text: str, at: int) -> tuple[str, int]:
    ch = text[at]
    if ch in ",[|>(":
        return ch, at + 1
    if ch in "\"'":
        return LITERAL, literal_end(text, at)
    if ch == "#":
        end = followed(text, name_end(text, at + 1, at), " \t\n)>%|")
        return text[at:end], end
    if ch == "<":
        return opening_token(text, at)
    if ch == "%":
        return percent_token(text, at)
    return closing_token(text, at) if ch in ")]" else word_token(text, at)


def refuse_token(text: str, at: int, symbol: str) -> NoReturn:
    fail(text, at, MISPLACED if symbol == DECLARED else PARAMETER if symbol == REFERENCE else SYNTAX)


def check_public_id(text: str, start: int, end: int) -> None:
    for i in range(start, end):
        if not (text[i].isascii() and (text[i].isalnum() or text[i] in PUBLIC_MARKS)):
            fail(text, i, PUBLIC_ID)


def refuse_percent(text: str, at: int, end: int) -> NoReturn:
    stop = at + 1
    while stop < end and in_name(text[stop]) and starts_name(text[at + 1]):
        stop += 1
    named = stop > at + 1 and stop < end and text[stop] == ";"
    fail(text, at if named or stop == end else stop, PARAMETER if named else INVALID)


def entity_text(text: str, start: int, end: int) -> str:
    parts: list[str] = []
    at = start
    while at < end:
        stop = at + 1
        if text[at] == "%":
            refuse_percent(text, at, end)
        if text[at] == "&":
            stop += 1 if text[stop] == "#" else 0
            while stop < end and in_name(text[stop]):
                stop += 1
            if stop == end:
                fail(text, at, INVALID)
            stop = reference_end(text, at, at)
        parts.append(numbered(text, at, stop) if text.startswith("&#", at) else text[at:stop])
        at = stop
    return "".join(parts)


class Doctype:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.state: str = "doctype"
        self.name: str = ""
        self.joined: list[str] = []
        self.kept: bool = True

    def __group(self: inout[Self], at: int, symbol: str) -> None:
        if symbol == "(":
            self.joined.append("")
        elif symbol in (",", "|"):
            if self.joined[-1] not in ("", symbol):
                fail(self.text, at, SYNTAX)
            self.joined[-1] = symbol
        elif symbol[:1] == ")":
            self.joined.pop()
            if len(self.joined) == 0:
                self.state = "close"

    def __literal(self: inout[Self], at: int, end: int, found: inout[Prolog]) -> None:
        if self.state.endswith("public"):
            check_public_id(self.text, at + 1, end - 1)
        elif self.state == "parameter named" and self.kept:
            entity_text(self.text, at + 1, end - 1)
        elif self.state == "entity named" and self.kept:
            value = entity_text(self.text, at + 1, end - 1)
            if self.name not in found.entities and self.name not in found.outside:
                found.entities[self.name] = value
        elif self.state == "entity system" and self.kept:
            if self.name not in found.entities and self.name not in found.outside:
                found.outside[self.name] = OUTSIDE

    def __note(self: inout[Self], at: int, symbol: str, end: int, found: inout[Prolog]) -> None:
        if symbol == LITERAL:
            self.__literal(at, end, found)
        elif self.state == "entity":
            self.name = self.text[at:end]
        elif symbol == "NDATA" and self.name in found.outside:
            found.outside[self.name] = BINARY
        elif symbol == REFERENCE:
            self.kept = found.standalone
        found.external = found.external or symbol == REFERENCE or self.state == "type system"

    def follow(self: inout[Self], at: int, symbol: str, end: int, found: inout[Prolog]) -> None:
        steps = STEPS[self.state]
        word = self.text[at:end] if symbol == NAMED else symbol
        step = word if word in steps else symbol
        if step not in steps:
            refuse_token(self.text, at, symbol)
        self.__note(at, step, end, found)
        self.state = steps[step]
        if self.state == "attributes":
            raise NotImplementedError("typethon's ElementTree does not read the `ATTLIST` of a document type")
        if self.state in ("model", "item", "after", "mixed", "close"):
            self.__group(at, step)


def read_doctype(text: str, start: int, found: inout[Prolog]) -> None:
    held = Doctype(text)
    at = start
    while held.state != "end":
        at = spaces_end(text, at)
        if at >= len(text):
            fail(text, at, NO_ELEMENT)
        symbol, end = prolog_token(text, at)
        held.follow(at, symbol, end, found)
        at = end
    found.end = at


def mark_width(text: str) -> int:
    return 1 if text.startswith("\ufeff") else 0


def read_prolog(text: str, first: int) -> Prolog:
    found = Prolog()
    found.end = first
    if is_declaration(text, first):
        read_declaration(text, first, found)
    typed = False
    while True:
        at = spaces_end(text, found.end)
        if at >= len(text):
            fail(text, len(text), NO_ELEMENT)
        symbol, end = prolog_token(text, at)
        found.end = end
        if symbol == ELEMENT:
            return found
        if symbol == "<!DOCTYPE" and not typed:
            read_doctype(text, end, found)
            typed = True
        elif symbol != SKIPPED:
            refuse_token(text, at, symbol)


def check_epilogue(text: str, start: int) -> None:
    at = spaces_end(text, start)
    while at < len(text):
        symbol, end = prolog_token(text, at)
        if symbol != SKIPPED:
            fail(text, at, JUNK)
        at = spaces_end(text, end)


def plain_ascii(data: bytes) -> str:
    return "".join(ch if ch.isascii() else "\x00" for ch in data.decode("latin-1"))


def marked_utf8(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    at = text.find("\ufffd")
    size = 0
    done = 0
    while at >= 0:
        size += len(text[done:at].encode())
        if data[size : size + 3] != b"\xef\xbf\xbd":
            return text[:at] + "\x00" + text[at + 1 :]
        size += 3
        done = at + 1
        at = text.find("\ufffd", done)
    return text


def utf8_text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return marked_utf8(data)


def declared_encoding(data: bytes) -> str:
    if not data.startswith(b"<?xml"):
        return ""
    head = data[: data.find(b"?>") + 2].decode("latin-1")
    if not is_declaration(head, 0):
        return ""
    held = Declaration(head, 0)
    while held.step():
        if held.name == "encoding":
            return held.value
    return ""


def document_text(data: bytes) -> tuple[str, int]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "\ufeff" + data.decode("utf-16"), 1
    if data.startswith(b"<\x00"):
        return data.decode("utf-16-le"), 0
    if data.startswith(b"\x00<"):
        return data.decode("utf-16-be"), 0
    if data.startswith(b"\xef\xbb\xbf"):
        rest = data[3:]
        encoding = declared_encoding(rest)
        width = 1 if encoding.lower() in UTF8_NAMES else 3
        return "\ufeff" * width + declared_text(rest, encoding), width
    return declared_text(data, declared_encoding(data)), 0


def declared_text(data: bytes, encoding: str) -> str:
    lowered = encoding.lower()
    if lowered in UTF8_NAMES:
        return utf8_text(data)
    if lowered in ("us-ascii", "ascii"):
        return plain_ascii(data)
    if lowered.startswith("utf-16"):
        head = data[: data.find(b"?>")].decode("latin-1")
        fail(head, head.find(encoding), 19)
    return data.decode(encoding)


def one_line_end(text: str) -> str:
    if "\r" not in text:
        return text
    return text.replace("\r\n", "\n").replace("\r", "\n")


def escaped_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def escaped_value(text: str) -> str:
    quoted = escaped_text(text).replace('"', "&quot;")
    return quoted.replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#09;")


def escaped_html_value(text: str) -> str:
    return text.replace("&", "&amp;").replace(">", "&gt;").replace('"', "&quot;")
