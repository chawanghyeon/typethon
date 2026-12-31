from typing import NoReturn, Self

from typethon import inout

__all__ = []

OPEN = 123
CLOSE = 125
STAR = 42
C_INT = 2147483647


def byte_at(text: str, at: int) -> int:
    return raw_text_byte(text, at) if at < raw_text_bytes(text) else -1


def is_one_of(byte: int, letters: str) -> bool:
    return byte >= 0 and byte < 128 and chr(byte) in letters


class Field:
    def __init__(self, name: str, slot: int, how: int) -> None:
        self.name: str = name
        self.slot: int = slot
        self.how: int = how


class Scan:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.at: int = 0
        self.out: TextMaker = TextMaker()
        self.how: str = ""
        self.spec: str = ""
        self.is_nested: bool = False

    def is_opened(self: inout[Self]) -> bool:
        while self.at < raw_text_bytes(self.text):
            start = self.at
            while byte_at(self.text, self.at) not in (OPEN, CLOSE, -1):
                self.at += 1
            self.out.add(byte_cut(self.text, start, self.at))
            brace = byte_at(self.text, self.at)
            if brace < 0:
                return False
            is_last = self.at + 1 == raw_text_bytes(self.text)
            if byte_at(self.text, self.at + 1) == brace:
                self.out.add_byte(brace)
                self.at += 2
            elif brace == OPEN and not is_last:
                self.at += 1
                return True
            else:
                raise ValueError(f"Single '{chr(brace)}' encountered in format string")
        return False

    def name(self: inout[Self]) -> str:
        start = self.at
        byte = -1
        while self.at < raw_text_bytes(self.text):
            byte = byte_at(self.text, self.at)
            self.at += 1
            if byte == OPEN:
                raise ValueError("unexpected '{' in field name")
            if is_one_of(byte, "}:!"):
                break
            if byte == 91:
                while byte_at(self.text, self.at) not in (93, -1):
                    self.at += 1
        if not is_one_of(byte, "}:!"):
            raise ValueError("expected '}' before end of string")
        found = byte_cut(self.text, start, self.at - 1)
        self.how = ""
        self.spec = ""
        self.is_nested = False
        if byte == 33:
            self.converted()
        elif byte == 58:
            self.specified()
        return found

    def converted(self: inout[Self]) -> None:
        if self.at >= raw_text_bytes(self.text):
            raise ValueError("end of string while looking for conversion specifier")
        after = next_letter(self.text, self.at)
        end = raw_text_bytes(self.text) if after < 0 else after
        self.how = byte_cut(self.text, self.at, end)
        self.at = end
        byte = byte_at(self.text, end)
        if byte >= 0:
            self.at += 1
        if byte == CLOSE:
            return
        if byte >= 0 and byte != 58:
            raise ValueError("expected ':' after conversion specifier")
        self.specified()

    def specified(self: inout[Self]) -> None:
        start = self.at
        open = 1
        while self.at < raw_text_bytes(self.text):
            byte = byte_at(self.text, self.at)
            self.at += 1
            if byte == OPEN:
                self.is_nested = True
                open += 1
            elif byte == CLOSE:
                open -= 1
                if open == 0:
                    self.spec = byte_cut(self.text, start, self.at - 1)
                    return
        raise ValueError("unmatched '{' in format spec")


def conversion(letter: str) -> int:
    if letter == "":
        return 0
    if letter not in ("r", "s", "a"):
        code = ord(letter)
        shown = letter if 32 < code < 127 else f"\\x{code:x}"
        raise ValueError(f"Unknown conversion specifier {shown}")
    return ord(letter)


def is_path(name: str) -> bool:
    return "." in name or "[" in name


class Template:
    def __init__(self, text: str, count: int) -> None:
        self.whole: Scan = Scan(text)
        self.inner: Scan = Scan("")
        self.outer: Field = Field("", 0, 0)
        self.is_inner: bool = False
        self.count: int = count
        self.used: int = 0
        self.name: str = ""
        self.slot: int = 0
        self.how: int = 0
        self.spec: str = ""

    def slot_of(self: inout[Self], name: str) -> int:
        if name != "" and not name.isdecimal():
            return -1
        if name == "" and self.used < 0:
            raise ValueError("cannot switch from manual field specification to automatic field numbering")
        if name != "" and self.used > 0:
            raise ValueError("cannot switch from automatic field numbering to manual field specification")
        if len(name) > 18:
            raise ValueError("Too many decimal digits in format string")
        if self.count < 0:
            raise ValueError("Format string contains positional fields")
        slot = self.used if name == "" else int(name)
        self.used = self.used + 1 if name == "" else -1
        if slot >= self.count:
            raise IndexError(f"Replacement index {slot} out of range for positional args tuple")
        return slot

    def take(self: inout[Self], name: str, how: str) -> None:
        cut = min([at for at in (name.find("."), name.find("["), len(name)) if at >= 0])
        self.name = name[:cut]
        self.slot = self.slot_of(self.name)
        if is_path(name):
            raise ValueError("typethon reads `{0.name}` and `{0[key]}` only in a template written at the call")
        self.how = conversion(how)

    def next(self: inout[Self]) -> bool:
        while True:
            if self.is_inner:
                if self.inner.is_opened():
                    self.take(self.inner.name(), self.inner.how)
                    if self.inner.is_nested:
                        raise ValueError("Max string recursion exceeded")
                    self.spec = self.inner.spec
                    return True
                self.is_inner = False
                self.spec = self.inner.out.done()
                self.name = self.outer.name
                self.slot = self.outer.slot
                self.how = self.outer.how
                return True
            if not self.whole.is_opened():
                return False
            self.take(self.whole.name(), self.whole.how)
            self.spec = self.whole.spec
            if not self.whole.is_nested:
                return True
            self.outer = Field(self.name, self.slot, self.how)
            self.inner = Scan(self.spec)
            self.is_inner = True

    def put(self: inout[Self], text: str) -> None:
        if self.is_inner:
            self.inner.out.add(text)
        else:
            self.whole.out.add(text)

    def refuse(self, name: str) -> str:
        if self.spec != "":
            raise TypeError(f"unsupported format string passed to {name}.__format__")
        return ""

    def is_named(self) -> bool:
        return self.slot < 0

    def missing(self) -> NoReturn:
        raise KeyError(self.name)

    def done(self: inout[Self]) -> str:
        return self.whole.out.done()


class Marks:
    def __init__(self, text: str, count: int, refusal: str, is_table: bool) -> None:
        self.text: str = text
        self.at: int = 0
        self.start: int = 0
        self.count: int = count
        self.refusal: str = refusal
        self.is_table: bool = is_table
        self.used: int = 0
        self.stage: int = 0
        self.slot: int = 0
        self.key: str = ""
        self.is_keyed: bool = False
        self.flags: str = ""
        self.width: int = 0
        self.exact: int = -1
        self.kind: int = 0
        self.out: TextMaker = TextMaker()

    def next(self: inout[Self]) -> bool:
        while True:
            if self.stage == 0:
                if not self.is_begun():
                    return False
                if self.wants_star():
                    return True
            if self.stage == 1:
                self.stage = 2
                self.exact = -1
                if self.has("."):
                    if self.wants_star():
                        return True
                    self.exact = self.size(C_INT, "precision too big")
            self.stage = 0
            if self.is_value():
                return True

    def is_begun(self: inout[Self]) -> bool:
        start = self.at
        while byte_at(self.text, self.at) not in (37, -1):
            self.at += 1
        self.out.add(byte_cut(self.text, start, self.at))
        if self.at >= raw_text_bytes(self.text):
            if not self.is_table and self.used < self.count:
                raise TypeError("not all arguments converted during string formatting")
            return False
        self.at += 1
        self.start = self.at
        self.is_keyed = byte_at(self.text, self.at) == 40
        if self.is_keyed:
            self.read_key()
        start = self.at
        while is_one_of(byte_at(self.text, self.at), "-+ #0"):
            self.at += 1
        self.flags = byte_cut(self.text, start, self.at)
        self.stage = 1
        self.width = 0
        if byte_at(self.text, self.at) != STAR:
            self.width = self.size(9223372036854775807, "width too big")
        return True

    def read_key(self: inout[Self]) -> None:
        if self.refusal != "":
            raise TypeError(self.refusal)
        self.at += 1
        start = self.at
        open = 1
        while open > 0:
            byte = byte_at(self.text, self.at)
            if byte < 0:
                raise ValueError("incomplete format key")
            open += 1 if byte == 40 else -1 if byte == 41 else 0
            self.at += 1
        self.key = byte_cut(self.text, start, self.at - 1)
        self.used = 0

    def has(self: inout[Self], letters: str) -> bool:
        if not is_one_of(byte_at(self.text, self.at), letters):
            return False
        self.at += 1
        return True

    def size(self: inout[Self], most: int, problem: str) -> int:
        found = 0
        while 48 <= byte_at(self.text, self.at) <= 57:
            digit = byte_at(self.text, self.at) - 48
            if found > (most - digit) // 10:
                raise ValueError(problem)
            found = found * 10 + digit
            self.at += 1
        return found

    def need(self: inout[Self], kind: int) -> None:
        if self.used >= self.count:
            raise TypeError("not enough arguments for format string")
        self.slot = self.used
        self.used += 1
        self.kind = kind

    def wants_star(self: inout[Self]) -> bool:
        if not self.has("*"):
            return False
        self.need(STAR)
        return True

    def is_value(self: inout[Self]) -> bool:
        self.has("hlL")
        if self.at >= raw_text_bytes(self.text):
            raise ValueError("incomplete format")
        place = self.at
        letter = letter_at(self.text, place)
        self.at += raw_text_bytes(letter)
        if letter == "%" and place == self.start:
            self.out.add("%")
            return False
        code = ord(letter)
        self.need(code)
        if code > 127 or letter not in "sracdiuoxXeEfFgG":
            shown = letter if 31 <= code <= 126 else "?"
            index = len(byte_cut(self.text, 0, place))
            raise ValueError(f"unsupported format character '{shown}' (0x{code:x}) at index {index}")
        return True

    def is_text(self) -> bool:
        return self.kind in (115, 114, 97)

    def refuse(self, name: str) -> None:
        letter = chr(self.kind)
        if letter == "*":
            raise TypeError("* wants int")
        if letter == "c":
            raise TypeError("%c requires int or char")
        if letter in "eEfFgG":
            raise TypeError(f"must be real number, not {name}")
        wanted = "a real number" if letter in "diu" else "an integer"
        raise TypeError(f"%{letter} format: {wanted} is required, not {name}")

    def is_named(self) -> bool:
        return self.is_keyed

    def missing(self) -> NoReturn:
        raise KeyError(self.key)

    def put_int(self: inout[Self], value: int) -> None:
        letter = chr(self.kind)
        if letter == "*":
            if self.stage == 1:
                self.width = value
            else:
                if value < -C_INT - 1 or value > C_INT:
                    raise OverflowError("Python int too large to convert to C int")
                self.exact = max(value, 0)
            return
        if letter in "eEfFgG":
            return self.put_float(float(value))
        if letter == "c":
            return self.put_text(percent_letter(value))
        if self.exact > C_INT - 3:
            raise OverflowError("precision too large")
        is_based = letter in "oxX"
        front = "-" if value < 0 else ""
        shown = int_formatted(value, letter if is_based else "d").removeprefix("-")
        if is_based and "#" in self.flags:
            front += "0" + letter
        self.put_number(front + "0" * (self.exact - len(shown)) + shown)

    def put_float(self: inout[Self], value: float) -> None:
        letter = chr(self.kind)
        if letter in "diu":
            return self.put_int(int(value))
        if letter not in "eEfFgG":
            return self.refuse("float")
        if self.exact > C_INT - 1024:
            raise ValueError("precision too big")
        spec = "#" if "#" in self.flags else ""
        self.put_number(float_formatted(value, f"{spec}.{6 if self.exact < 0 else self.exact}{letter}"))

    def put_str(self: inout[Self], text: str) -> None:
        if self.kind != 99 or len(text) != 1:
            return self.refuse("str")
        self.put_text(text)

    def put_number(self: inout[Self], text: str) -> None:
        if not text.startswith("-"):
            text = ("+" if "+" in self.flags else " " if " " in self.flags else "") + text
        room = abs(self.width) - len(text)
        is_left = "-" in self.flags or self.width < 0
        if room <= 0 or is_left or "0" not in self.flags:
            return self.put_laid(text)
        head = 1 if text[0] in "+- " else 0
        if "#" in self.flags and self.kind in (111, 120, 88):
            head += 2
        self.out.add(text[:head] + "0" * room + text[head:])

    def put_text(self: inout[Self], text: str) -> None:
        cuts = self.exact >= 0 and self.kind != 99
        self.put_laid(text[: self.exact] if cuts else text)

    def put_laid(self: inout[Self], text: str) -> None:
        fill = " " * (abs(self.width) - len(text))
        if "-" in self.flags or self.width < 0:
            self.out.add(text + fill)
        else:
            self.out.add(fill + text)

    def done(self: inout[Self]) -> str:
        return self.out.done()


def any_marked(marks: inout[Marks], value: Any) -> None:
    held = value.value
    if marks.is_text():
        shown = str(value) if marks.kind == 115 else repr(value)
        marks.put_text(ascii_text(shown) if marks.kind == 97 else shown)
    elif isinstance(held, bool):
        marks.put_int(int(held))
    elif isinstance(held, int):
        marks.put_int(held)
    elif isinstance(held, float):
        marks.put_float(held)
    elif isinstance(held, str):
        marks.put_str(held)
    else:
        marks.refuse(any_kind(value))
