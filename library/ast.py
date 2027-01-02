from typing import NoReturn, Self

from typethon import inout

__all__ = ["literal_eval"]

__lacks__ = {
    "parse": "typethon reads no Python source; `ast.literal_eval` reads a literal",
    "unparse": "typethon writes no Python source; write the text with an f-string",
    "walk": "typethon reads no Python source; `ast.literal_eval` reads a literal",
    "NodeVisitor": "typethon reads no Python source; `ast.literal_eval` reads a literal",
    "dump": "typethon reads no Python source; `ast.literal_eval` reads a literal",
}

MAX_DEPTH = 200
DECIMAL = "0123456789"
SIXTEEN = "0123456789abcdef"
SIGNS = "+-"
QUOTES = "\"'"
CLOSERS = ")]}"
SIMPLE = "\\'\"abfnrtv"
MEANINGS = "\\'\"\a\b\f\n\r\t\v"
OPERATORS = "+-*/%@&|^"
HELD = "the result of literal_eval is an Any, which holds texts, numbers, lists, tuples and dicts with text keys"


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


def negated(number: Any) -> Any:
    if isinstance(number, float):
        return Any(-number)
    value: int = number
    return Any(-value)


class Reader:
    def __init__(self, text: str) -> None:
        self.is_plain: bool = False
        self.text: str = text
        self.at: int = 0
        self.opened: list[str] = []
        self.lines: list[int] = []

    def peek(self) -> str:
        return self.text[self.at : self.at + 1]

    def line(self) -> int:
        return self.text[: self.at].count("\n") + 1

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
        while self.at < len(self.text):
            ch = self.text[self.at]
            if ch == "#":
                end = self.text.find("\n", self.at)
                self.at = len(self.text) if end < 0 else end
            elif ch == "\\" and self.text[self.at + 1 : self.at + 2] == "\n":
                self.at += 2
            elif ch in " \t\f" or (ch == "\n" and len(self.opened) > 0):
                self.at += 1
            else:
                return

    def blank_lines(self: inout[Self]) -> None:
        self.skip()
        while self.peek() == "\n":
            self.at += 1
            self.skip()

    def whole(self: inout[Self]) -> Any:
        self.blank_lines()
        if self.at >= len(self.text):
            raise SyntaxError("invalid syntax (<unknown>, line 0)")
        if self.at > 0 and self.text[self.at - 1] in " \t\f":
            raise SyntaxError(self.where("unexpected indent"))
        made = self.grouped("\n")
        self.blank_lines()
        if self.at < len(self.text):
            raise SyntaxError(self.where("invalid syntax"))
        return made

    def items(self: inout[Self], close: str, rows: inout[list[Any]]) -> bool:
        commas = 0
        self.skip()
        while self.peek() != close and not (close == "\n" and self.peek() == ""):
            if len(rows) > commas:
                raise SyntaxError(self.adjacent())
            rows.append(self.value())
            self.after_value()
            if self.peek() == ",":
                self.at += 1
                commas += 1
                self.skip()
        return len(rows) != 1 or commas > 0

    def grouped(self: inout[Self], close: str) -> Any:
        rows: list[Any] = []
        if self.items(close, rows):
            self.is_plain = False
            return any_whole(tuple(rows))
        return rows.pop()

    def value(self: inout[Self]) -> Any:
        self.skip()
        ch = self.peek()
        after = self.text[self.at + 1 : self.at + 2]
        if ch == "":
            raise SyntaxError(self.fault())
        if ch in SIGNS:
            return self.signed()
        if ch in DECIMAL or (ch == "." and after != "" and after in DECIMAL):
            self.is_plain = True
            return self.number(False)
        if ch == "(":
            return self.nested(ch)
        self.is_plain = False
        if ch in QUOTES:
            return self.texts()
        if ch in "[{":
            made = self.nested(ch)
            self.is_plain = False
            return made
        return self.word()

    def after_value(self: inout[Self]) -> None:
        self.skip()
        ch = self.peek()
        if ch == "":
            return
        two = self.text[self.at : self.at + 2]
        if ch in "([.<>" or ch in OPERATORS or two == "==" or two == "!=":
            raise ValueError(self.malformed(joint(ch)))
        following = self.text[self.at : word_end(self.text, self.at)]
        if following in ("and", "or", "if", "in", "is", "not", "for"):
            raise ValueError(self.malformed("Compare"))

    def signed(self: inout[Self]) -> Any:
        is_minus = self.peek() == "-"
        self.at += 1
        self.skip()
        ch = self.peek()
        after = self.text[self.at + 1 : self.at + 2]
        if ch == "":
            raise SyntaxError(self.fault())
        if ch in DECIMAL or (ch == "." and after != "" and after in DECIMAL):
            self.is_plain = False
            return self.number(is_minus)
        made = self.value()
        if not self.is_plain:
            raise ValueError(self.malformed("UnaryOp"))
        self.is_plain = False
        return negated(made) if is_minus else made

    def nested(self: inout[Self], bracket: str) -> Any:
        if len(self.opened) >= MAX_DEPTH:
            raise SyntaxError(self.where("too many nested parentheses"))
        self.lines.append(self.line())
        self.opened.append(bracket)
        self.at += 1
        made = self.within(bracket)
        self.at += 1
        self.opened.pop()
        self.lines.pop()
        return made

    def within(self: inout[Self], bracket: str) -> Any:
        if bracket == "(":
            return self.grouped(")")
        if bracket == "{":
            return self.table()
        rows: list[Any] = []
        self.items("]", rows)
        return Any(hold(rows))

    def table(self: inout[Self]) -> Any:
        made: dict[str, Any] = {}
        self.skip()
        while self.peek() != "}":
            key = self.key(len(made) == 0)
            made[key] = self.value()
            self.after_value()
            if self.peek() == ",":
                self.at += 1
                self.skip()
            elif self.peek() != "}":
                raise SyntaxError(self.adjacent())
        return Any(hold(made))

    def key(self: inout[Self], is_first: bool) -> str:
        key = self.value()
        self.after_value()
        ch = self.peek()
        if ch != "" and ch in ",}":
            if is_first:
                raise ValueError(f"{HELD}: it has no set")
            raise SyntaxError(self.where("':' expected after dictionary key"))
        if ch != ":":
            raise SyntaxError(self.adjacent())
        self.at += 1
        if isinstance(key, str):
            return key
        raise ValueError(f"{HELD}: the keys of its dicts are texts")

    def number(self: inout[Self], is_minus: bool) -> Any:
        start = self.at
        prefix = self.text[start : start + 2].lower()
        if prefix == "0x" or prefix == "0o" or prefix == "0b":
            value = self.prefixed(prefix)
            return Any(value if is_minus else -value)
        self.at = digits_end(self.text, start)
        is_whole = self.peek() != "."
        if not is_whole:
            self.at = digits_end(self.text, self.at + 1)
        if self.peek().lower() == "e":
            self.exponent()
            is_whole = False
        self.check_end("decimal")
        digits = ("-" if is_minus else "") + self.text[start : self.at].replace("_", "")
        if not is_whole:
            return Any(float(digits))
        self.check_zeros(digits.lstrip("-"))
        return Any(int(digits))

    def exponent(self: inout[Self]) -> None:
        start = self.at + 1
        sign = self.text[start : start + 1]
        if sign == "+" or sign == "-":
            start += 1
        end = digits_end(self.text, start)
        if end == start:
            raise SyntaxError(self.where("invalid decimal literal"))
        self.at = end

    def check_end(self, kind: str) -> None:
        ch = self.peek()
        if ch == "j" or ch == "J":
            raise ValueError(f"{HELD}: it has no complex number")
        if ch != "" and (ch.isalnum() or ch == "_"):
            raise SyntaxError(self.where(f"invalid {kind} literal"))

    def check_zeros(self, digits: str) -> None:
        if digits.startswith("0") and digits.strip("0"):
            raise SyntaxError(
                self.where(
                    "leading zeros in decimal integer literals are not permitted; use an 0o prefix for octal integers"
                )
            )

    def prefixed(self: inout[Self], prefix: str) -> int:
        base, kind = 16, "hexadecimal"
        if prefix == "0o":
            base, kind = 8, "octal"
        elif prefix == "0b":
            base, kind = 2, "binary"
        start = self.at + 2
        self.at = word_end(self.text, start)
        digits = self.text[start : self.at]
        value = based(digits, base)
        if digits == "" or digits.endswith("_") or "__" in digits or value > 0:
            raise SyntaxError(self.where(f"invalid {kind} literal"))
        return value

    def word(self: inout[Self]) -> Any:
        end = word_end(self.text, self.at)
        name = self.text[self.at : end]
        if name == "":
            if self.text[self.at : self.at + 3] == "...":
                raise ValueError(f"{HELD}: it has no Ellipsis")
            raise SyntaxError(self.fault())
        following = self.text[end : end + 1]
        if following != "" and following in QUOTES:
            return self.prefixed_text(name.lower())
        if name not in ("True", "False", "None"):
            raise ValueError(self.malformed("Name"))
        self.at = end
        return Any(None) if name == "None" else Any(name == "True")

    def prefixed_text(self: inout[Self], prefix: str) -> Any:
        if prefix in ("b", "br", "rb"):
            return self.octets()
        if prefix in ("f", "fr", "rf", "t", "tr", "rt"):
            raise ValueError(self.malformed("JoinedStr"))
        if prefix != "r" and prefix != "u":
            raise SyntaxError(self.where("invalid syntax"))
        return self.texts()

    def octets(self: inout[Self]) -> Any:
        found: list[int] = []
        while True:
            end = word_end(self.text, self.at)
            prefix = self.text[self.at : end].lower()
            mark = self.text[end : end + 1]
            if mark == "" or mark not in QUOTES:
                break
            if prefix not in ("b", "br", "rb"):
                raise SyntaxError(self.where("cannot mix bytes and nonbytes literals"))
            self.at = end
            for ch in self.quoted("r" in prefix, True):
                if ord(ch) > 255:
                    raise SyntaxError(self.where("bytes can only contain ASCII literal characters"))
                found.append(ord(ch))
            self.skip()
        return any_whole(bytes_from(found, "bytes"))

    def starts_text(self) -> bool:
        ch = self.peek()
        if ch != "" and ch in "rRuU":
            ch = self.text[self.at + 1 : self.at + 2]
        return ch != "" and ch in QUOTES

    def texts(self: inout[Self]) -> Any:
        parts: list[str] = []
        while self.starts_text():
            is_raw = self.peek() in "rR"
            if self.peek() not in QUOTES:
                self.at += 1
            parts.append(self.quoted(is_raw, False))
            self.skip()
        return Any("".join(parts))

    def quoted(self: inout[Self], is_raw: bool, is_bytes: bool) -> str:
        first = self.line()
        mark = self.peek()
        if self.text[self.at : self.at + 3] == mark * 3:
            mark = mark * 3
        self.at += len(mark)
        pieces: list[str] = []
        while self.text[self.at : self.at + len(mark)] != mark:
            ch = self.peek()
            if ch == "" or (ch == "\n" and len(mark) == 1):
                raise SyntaxError(self.unterminated(len(mark), first))
            if ch != "\\":
                pieces.append(ch)
                self.at += 1
            elif is_raw:
                pieces.append(self.text[self.at : self.at + 2])
                self.at = min(self.at + 2, len(self.text))
            else:
                pieces.append(self.escape(is_bytes))
        self.at += len(mark)
        return "".join(pieces)

    def unterminated(self, marks: int, first: int) -> str:
        kind = "triple-quoted string" if marks == 3 else "string"
        return f"unterminated {kind} literal (detected at line {self.line()}) (<unknown>, line {first})"

    def escape(self: inout[Self], is_bytes: bool) -> str:
        self.at += 1
        code = self.peek()
        if code == "":
            return ""
        if code in "01234567":
            return self.octal()
        if code == "x" or (not is_bytes and code in "uU"):
            return self.hexadecimal(code)
        if code == "N" and not is_bytes:
            raise ValueError("typethon does not read \\N{...} escapes in literal_eval")
        self.at += 1
        if code == "\n":
            return ""
        place = SIMPLE.find(code)
        return MEANINGS[place] if place >= 0 else "\\" + code

    def octal(self: inout[Self]) -> str:
        value = 0
        for ch in self.text[self.at : self.at + 3]:
            if ch not in "01234567":
                break
            value = value * 8 + ord(ch) - 48
            self.at += 1
        return chr(value)

    def hexadecimal(self: inout[Self], code: str) -> str:
        width = 2 if code == "x" else 4 if code == "u" else 8
        digits = self.text[self.at + 1 : self.at + 1 + width]
        value = -based(digits, 16)
        if len(digits) < width or "_" in digits or value < 0:
            raise SyntaxError(self.where(f"(unicode error) truncated \\{code}{'X' * width} escape"))
        if value > 1114111:
            raise SyntaxError(self.where("(unicode error) illegal Unicode character"))
        self.at += 1 + width
        return chr(value)


def literal_eval(node_or_string: str) -> Any:
    if "\0" in node_or_string:
        raise SyntaxError("source code string cannot contain null bytes")
    source = node_or_string.lstrip(" \t").replace("\r\n", "\n").replace("\r", "\n")
    return Reader(source).whole()
