from __future__ import annotations

from typing import Final, Self

from typethon import inout

MAX_DEPTH: Final = 200
DECIMAL: Final = "0123456789"
SIXTEEN: Final = "0123456789abcdef"
SIGNS: Final = "+-"
QUOTES: Final = "\"'"
CLOSERS: Final = ")]}"
SIMPLE: Final = "\\'\"abfnrtv"
MEANINGS: Final = "\\'\"\a\b\f\n\r\t\v"
OPERATORS: Final = "+-*/%@&|^"
HELD: Final = "the result of literal_eval is an Any, which holds what JSON holds"


def digits_end(text: str, start: int) -> int:
    at = start
    while at < len(text):
        if text[at] in DECIMAL:
            at += 1
        elif text[at] == "_" and at > start and at + 1 < len(text) and text[at + 1] in DECIMAL:
            at += 2
        else:
            return at
    return at


def word_end(text: str, start: int) -> int:
    at = start
    while at < len(text) and (text[at].isalnum() or text[at] == "_"):
        at += 1
    return at


def quoted(text: str) -> str:
    pieces: list[str] = ['"']
    for ch in text:
        if ch in '"\\':
            pieces.append("\\" + ch)
        elif ord(ch) < 32:
            pieces.append(f"\\u{ord(ch):04x}")
        else:
            pieces.append(ch)
    pieces.append('"')
    return "".join(pieces)


def real(digits: str) -> str:
    value = float(digits.replace("_", ""))
    return "Infinity" if value == float("inf") else str(value)


def based(digits: str, base: int) -> int:
    value = 0
    for ch in digits.lower():
        if ch == "_":
            continue
        place = SIXTEEN.find(ch)
        if place < 0 or place >= base:
            return 1
        if value < (place + base - 2 - 9223372036854775807) // base:
            raise ValueError(f"{HELD}: its numbers with a base prefix have 64 bits")
        value = value * base - place
    return value


def joint(ch: str) -> str:
    if ch == "(":
        return "Call"
    if ch == "[":
        return "Subscript"
    if ch == ".":
        return "Attribute"
    if ch in OPERATORS:
        return "BinOp"
    return "Compare"


class Reader:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.ttw__at: int = 0
        self.opened: list[str] = []
        self.lines: list[int] = []
        self.signs: int = 0
        self.out: list[str] = []

    def peek(self) -> str:
        return self.text[self.ttw__at : self.ttw__at + 1]

    def line(self) -> int:
        return self.text[: self.ttw__at].count("\n") + 1

    def where(self, message: str) -> str:
        return f"{message} (<unknown>, line {self.line()})"

    def malformed(self, kind: str) -> str:
        return f"malformed node or string on line {self.line()}: <ast.{kind} object>"

    def fault(self) -> str:
        ch = self.peek()
        if ch == "" and len(self.opened) > 0:
            return f"{self.opened[-1]!r} was never closed (<unknown>, line {self.lines[-1]})"
        if ch == "" or ch not in CLOSERS:
            return self.where("invalid syntax")
        if len(self.opened) == 0:
            return self.where(f"unmatched {ch!r}")
        if "([{".find(self.opened[-1]) == CLOSERS.find(ch):
            return self.where("invalid syntax")
        return self.where(f"closing parenthesis {ch!r} does not match opening parenthesis {self.opened[-1]!r}")

    def adjacent(self) -> str:
        ch = self.peek()
        starts = ch != "" and (ch.isalnum() or ch in "_\"'([{")
        if starts and len(self.opened) > 0:
            return self.where("invalid syntax. Perhaps you forgot a comma?")
        return self.fault()

    def skip(self: inout[Self]) -> None:
        while self.ttw__at < len(self.text):
            ch = self.text[self.ttw__at]
            if ch == "#":
                end = self.text.find("\n", self.ttw__at)
                self.ttw__at = len(self.text) if end < 0 else end
            elif ch == "\\" and self.text[self.ttw__at + 1 : self.ttw__at + 2] == "\n":
                self.ttw__at += 2
            elif ch in " \t\f" or (ch == "\n" and len(self.opened) > 0):
                self.ttw__at += 1
            else:
                return

    def blank_lines(self: inout[Self]) -> None:
        self.skip()
        while self.peek() == "\n":
            self.ttw__at += 1
            self.skip()

    def whole(self: inout[Self]) -> None:
        self.blank_lines()
        if self.ttw__at >= len(self.text):
            raise SyntaxError("invalid syntax (<unknown>, line 0)")
        if self.ttw__at > 0 and self.text[self.ttw__at - 1] in " \t\f":
            raise SyntaxError(self.where("unexpected indent"))
        self.out.append("[")
        if self.items("\n"):
            self.out.append("]")
        else:
            self.out[0] = ""
        self.blank_lines()
        if self.ttw__at < len(self.text):
            raise SyntaxError(self.where("invalid syntax"))

    def items(self: inout[Self], close: str) -> bool:
        count = 0
        commas = 0
        self.skip()
        while self.peek() != close and not (close == "\n" and self.peek() == ""):
            if count > commas:
                raise SyntaxError(self.adjacent())
            if count > 0:
                self.out.append(",")
            self.value()
            self.after_value()
            count += 1
            if self.peek() == ",":
                self.ttw__at += 1
                commas += 1
                self.skip()
        return count != 1 or commas > 0

    def value(self: inout[Self]) -> None:
        self.skip()
        ch = self.peek()
        after = self.text[self.ttw__at + 1 : self.ttw__at + 2]
        if ch == "":
            raise SyntaxError(self.fault())
        if ch in SIGNS:
            self.signed(ch == "-")
        elif ch in DECIMAL or (ch == "." and after != "" and after in DECIMAL):
            self.out.append(self.number())
        elif ch in QUOTES:
            self.texts()
        elif ch in "([{":
            self.nested(ch)
        else:
            self.word()

    def after_value(self: inout[Self]) -> None:
        self.skip()
        ch = self.peek()
        if ch == "":
            return
        two = self.text[self.ttw__at : self.ttw__at + 2]
        if ch in "([.<>" or ch in OPERATORS or two == "==" or two == "!=":
            raise ValueError(self.malformed(joint(ch)))
        following = self.text[self.ttw__at : word_end(self.text, self.ttw__at)]
        if following in ("and", "or", "if", "in", "is", "not", "for"):
            raise ValueError(self.malformed("Compare"))

    def signed(self: inout[Self], minus: bool) -> None:
        sign = len(self.out)
        self.out.append("")
        self.ttw__at += 1
        self.signs += 1
        counted = self.signs
        self.value()
        given = "".join(self.out[sign:])
        if self.signs > counted or given == "" or given[0] not in "0123456789I":
            raise ValueError(self.malformed("UnaryOp"))
        if minus and given != "0":
            self.out[sign] = "-"

    def nested(self: inout[Self], bracket: str) -> None:
        if len(self.opened) >= MAX_DEPTH:
            raise SyntaxError(self.where("too many nested parentheses"))
        self.lines.append(self.line())
        self.opened.append(bracket)
        self.ttw__at += 1
        if bracket == "{":
            self.table()
        else:
            self.sequence(bracket)
        self.ttw__at += 1
        self.opened.pop()
        self.lines.pop()

    def sequence(self: inout[Self], bracket: str) -> None:
        start = len(self.out)
        self.out.append("[")
        several = self.items(")" if bracket == "(" else "]")
        if several or bracket == "[":
            self.out.append("]")
        else:
            self.out[start] = ""

    def table(self: inout[Self]) -> None:
        self.out.append("{")
        self.skip()
        count = 0
        while self.peek() != "}":
            if count > 0:
                self.out.append(",")
            self.key(count)
            self.value()
            self.after_value()
            count += 1
            if self.peek() == ",":
                self.ttw__at += 1
                self.skip()
            elif self.peek() != "}":
                raise SyntaxError(self.adjacent())
        self.out.append("}")

    def key(self: inout[Self], count: int) -> None:
        start = len(self.out)
        self.value()
        self.after_value()
        ch = self.peek()
        if ch != "" and ch in ",}" and count == 0:
            raise ValueError(f"{HELD}: it has no set")
        if ch in ",}" and ch != "":
            raise SyntaxError(self.where("':' expected after dictionary key"))
        if ch != ":":
            raise SyntaxError(self.adjacent())
        if not "".join(self.out[start:]).startswith('"'):
            raise ValueError(f"{HELD}: the keys of its dicts are texts")
        self.ttw__at += 1
        self.out.append(":")

    def number(self: inout[Self]) -> str:
        start = self.ttw__at
        prefix = self.text[start : start + 2].lower()
        if prefix == "0x" or prefix == "0o" or prefix == "0b":
            return self.prefixed(prefix)
        self.ttw__at = digits_end(self.text, start)
        whole = self.peek() != "."
        if not whole:
            self.ttw__at = digits_end(self.text, self.ttw__at + 1)
        if self.peek().lower() == "e":
            self.exponent()
            whole = False
        self.check_end("decimal")
        digits = self.text[start : self.ttw__at]
        return self.integer(digits) if whole else real(digits)

    def exponent(self: inout[Self]) -> None:
        start = self.ttw__at + 1
        sign = self.text[start : start + 1]
        if sign == "+" or sign == "-":
            start += 1
        end = digits_end(self.text, start)
        if end == start:
            raise SyntaxError(self.where("invalid decimal literal"))
        self.ttw__at = end

    def check_end(self, kind: str) -> None:
        ch = self.peek()
        if ch == "j" or ch == "J":
            raise ValueError(f"{HELD}: it has no complex number")
        if ch != "" and (ch.isalnum() or ch == "_"):
            raise SyntaxError(self.where(f"invalid {kind} literal"))

    def integer(self, digits: str) -> str:
        plain = digits.replace("_", "")
        kept = plain.lstrip("0")
        if kept == "":
            return "0"
        if len(kept) < len(plain):
            raise SyntaxError(
                self.where(
                    "leading zeros in decimal integer literals are not permitted; use an 0o prefix for octal integers"
                )
            )
        return kept

    def prefixed(self: inout[Self], prefix: str) -> str:
        base, kind = 16, "hexadecimal"
        if prefix == "0o":
            base, kind = 8, "octal"
        elif prefix == "0b":
            base, kind = 2, "binary"
        start = self.ttw__at + 2
        self.ttw__at = word_end(self.text, start)
        digits = self.text[start : self.ttw__at]
        value = based(digits, base)
        if digits == "" or digits.endswith("_") or "__" in digits or value > 0:
            raise SyntaxError(self.where(f"invalid {kind} literal"))
        return str(value).lstrip("-")

    def word(self: inout[Self]) -> None:
        end = word_end(self.text, self.ttw__at)
        name = self.text[self.ttw__at : end]
        if name == "":
            if self.text[self.ttw__at : self.ttw__at + 3] == "...":
                raise ValueError(f"{HELD}: it has no Ellipsis")
            raise SyntaxError(self.fault())
        following = self.text[end : end + 1]
        if following != "" and following in QUOTES:
            self.prefixed_text(name.lower())
            return
        known = {"True": "true", "False": "false", "None": "null"}
        if name not in known:
            raise ValueError(self.malformed("Name"))
        self.out.append(known[name])
        self.ttw__at = end

    def prefixed_text(self: inout[Self], prefix: str) -> None:
        if prefix == "b" or prefix == "br" or prefix == "rb":
            raise ValueError(f"{HELD}: it has no bytes")
        if prefix == "f" or prefix == "fr" or prefix == "rf":
            raise ValueError(self.malformed("JoinedStr"))
        if prefix != "r" and prefix != "u":
            raise SyntaxError(self.where("invalid syntax"))
        self.texts()

    def starts_text(self) -> bool:
        ch = self.peek()
        if ch != "" and ch in "rRuU":
            ch = self.text[self.ttw__at + 1 : self.ttw__at + 2]
        return ch != "" and ch in QUOTES

    def texts(self: inout[Self]) -> None:
        parts: list[str] = []
        while self.starts_text():
            parts.append(self.text_literal())
            self.skip()
        self.out.append(quoted("".join(parts)))

    def text_literal(self: inout[Self]) -> str:
        raw = self.peek() in "rR"
        if self.peek() not in QUOTES:
            self.ttw__at += 1
        first = self.line()
        mark = self.peek()
        if self.text[self.ttw__at : self.ttw__at + 3] == mark * 3:
            mark = mark * 3
        self.ttw__at += len(mark)
        pieces: list[str] = []
        while self.text[self.ttw__at : self.ttw__at + len(mark)] != mark:
            ch = self.peek()
            if ch == "" or (ch == "\n" and len(mark) == 1):
                raise SyntaxError(self.unterminated(len(mark), first))
            if ch != "\\":
                pieces.append(ch)
                self.ttw__at += 1
            elif raw:
                pieces.append(self.text[self.ttw__at : self.ttw__at + 2])
                self.ttw__at = min(self.ttw__at + 2, len(self.text))
            else:
                pieces.append(self.escape())
        self.ttw__at += len(mark)
        return "".join(pieces)

    def unterminated(self, marks: int, first: int) -> str:
        kind = "triple-quoted string" if marks == 3 else "string"
        return f"unterminated {kind} literal (detected at line {self.line()}) (<unknown>, line {first})"

    def escape(self: inout[Self]) -> str:
        self.ttw__at += 1
        code = self.peek()
        if code == "":
            return ""
        if code in "01234567":
            return self.octal()
        if code in "xuU":
            return self.hexadecimal(code)
        if code == "N":
            raise ValueError("typethon does not read \\N{...} escapes in literal_eval")
        self.ttw__at += 1
        if code == "\n":
            return ""
        place = SIMPLE.find(code)
        return MEANINGS[place] if place >= 0 else "\\" + code

    def octal(self: inout[Self]) -> str:
        value = 0
        for ch in self.text[self.ttw__at : self.ttw__at + 3]:
            if ch not in "01234567":
                break
            value = value * 8 + ord(ch) - 48
            self.ttw__at += 1
        return chr(value)

    def hexadecimal(self: inout[Self], code: str) -> str:
        width = 2 if code == "x" else 4 if code == "u" else 8
        digits = self.text[self.ttw__at + 1 : self.ttw__at + 1 + width]
        value = -based(digits, 16)
        if len(digits) < width or "_" in digits or value < 0:
            raise SyntaxError(self.where(f"(unicode error) truncated \\{code}{'X' * width} escape"))
        if value > 1114111:
            raise SyntaxError(self.where("(unicode error) illegal Unicode character"))
        self.ttw__at += 1 + width
        return chr(value)


def literal_eval(node_or_string: str) -> str:
    if "\0" in node_or_string:
        raise SyntaxError("source code string cannot contain null bytes")
    source = node_or_string.lstrip(" \t").replace("\r\n", "\n").replace("\r", "\n")
    reader = Reader(source)
    reader.whole()
    return "".join(reader.out)


__all__ = ["literal_eval"]
