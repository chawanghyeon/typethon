from typethon import inout


def next_letter(text: str, at: int) -> int: ...


def letter_at(text: str, at: int) -> str: ...


def raw_text_letter(byte: int) -> str: ...


@inner
def str_cut(text: str, start: int, count: int, step: int) -> str: ...


@inner
def str_first(text: str, part: str, start: int, stop: int) -> int: ...


@inner
def str_last(text: str, part: str, start: int, stop: int) -> int: ...


def str_count(text: str, part: str) -> int: ...


def byte_seek(text: str, part: str, start: int) -> int: ...


def byte_cut(text: str, start: int, stop: int) -> str: ...


@inner
def str_stands(text: str, part: str, at: int) -> bool: ...


def letter_byte(text: str, letter: int) -> int: ...


def stands_at(text: str, part: str, start: int, stop: int, last: bool) -> bool:
    size = raw_text_bytes(part)
    return size <= stop - start and str_stands(text, part, stop - size if last else start)


@inner
def str_replaced(text: str, old: str, count: int, new: str) -> str: ...


@inner
def str_stripped(text: str, letters: str, how: int) -> str: ...


@inner
def str_cased(text: str, how: int) -> str: ...


@inner
def str_is(text: str, how: int) -> bool: ...


def letter_number(text: str) -> int: ...


def number_letter(number: int) -> str: ...


@inner
def int_state(text: str, base: int) -> int: ...


@inner
def int_read(text: str, base: int) -> int: ...


def is_float(text: str) -> bool: ...


@inner
def float_read(text: str) -> float: ...


def format_problem(spec: str, of: str) -> str: ...


@inner
def int_formatted(value: int, spec: str) -> str: ...


@inner
def float_formatted(value: float, spec: str) -> str: ...


@inner
def str_formatted(value: str, spec: str) -> str: ...


def checked_spec(spec: str, of: str) -> None:
    problem = format_problem(spec, of)
    if problem != "":
        raise ValueError(problem)


def percent_letter(code: int) -> str:
    if code < 0 or code > 1114111:
        raise OverflowError("%c arg not in range(0x110000)")
    return chr(code)


def percent_spec(flags: str, wide: int, is_star: bool, exact: int, is_exact: bool, kind: str) -> str:
    is_left = "-" in flags or (is_star and wide < 0)
    spec = "<" if is_left else ">"
    if kind != "s":
        spec += "+" if "+" in flags else " " if " " in flags else ""
        spec += "#" if "#" in flags else ""
    size = -wide if is_star and wide < 0 else wide
    if size > 0:
        if "0" in flags and not is_left and kind != "s":
            spec = spec[1:] + "0"
        spec += str(size)
    if exact >= 0 or is_exact:
        spec += f".{exact if exact > 0 else 0}"
    return spec + kind


def ascii_text(text: str) -> str:
    if text.isascii():
        return text
    out = TextMaker()
    for letter in text:
        code = ord(letter)
        if code < 128:
            out.add(letter)
        elif code < 256:
            out.add(f"\\x{code:02x}")
        elif code < 65536:
            out.add(f"\\u{code:04x}")
        else:
            out.add(f"\\U{code:08x}")
    return out.done()


def format_int(out: inout[TextMaker], value: int, spec: str) -> None:
    if spec == "":
        show_int(out, value)
        return
    out.reserve(32)
    if was_put(out, put_int(raw_text_part(out.text, out.size), out.room, value, spec)):
        return
    checked_spec(spec, "int")
    if spec[-1] == "c" and (value < 0 or value > 1114111):
        raise OverflowError("%c arg not in range(0x110000)")
    if spec[-1] == "c":
        chr(value)
    out.add(int_formatted(value, spec))


def format_padded(out: inout[TextMaker], value: int, width: int, fill: int) -> None:
    out.reserve(24)
    was_put(out, put_padded(raw_text_part(out.text, out.size), value, width, fill))


def format_fixed(out: inout[TextMaker], value: float, places: int, width: int) -> None:
    out.reserve(48)
    if not was_put(out, put_fixed(raw_text_part(out.text, out.size), value, places, width)):
        format_float(out, value, f"{width if width > 0 else ''}.{places}f")


def format_bool(out: inout[TextMaker], value: bool, spec: str) -> None:
    if spec == "":
        out.add(str(value))
        return
    checked_spec(spec, "bool")
    out.add(int_formatted(int(value), spec))


def format_float(out: inout[TextMaker], value: float, spec: str) -> None:
    if spec == "":
        show_float(out, value)
        return
    out.reserve(32)
    if was_put(out, put_float(raw_text_part(out.text, out.size), out.room, value, spec)):
        return
    checked_spec(spec, "float")
    out.add(float_formatted(value, spec))


def format_str(out: inout[TextMaker], value: str, spec: str) -> None:
    checked_spec(spec, "str")
    out.add(str_formatted(value, spec))


@inner
def str_next_spot(text: str, at: int) -> int:
    if raw_text_letters(text) == raw_text_bytes(text):
        return at + 1 if at + 1 < raw_text_bytes(text) else -1
    return next_letter(text, at)


@inner
def str_at_spot(text: str, at: int) -> str:
    byte = raw_text_byte(text, at)
    if byte < 128:
        return raw_text_letter(byte)
    return letter_at(text, at)


@inner
def str_item(text: str, at: int) -> str:
    size = raw_text_letters(text)
    place = at + size if at < 0 else at
    if place < 0 or place >= size:
        fail_index("string index out of range")
    if size == raw_text_bytes(text):
        return raw_text_letter(raw_text_byte(text, place))
    return str_cut(text, place, 1, 1)


@inner
def str_slice(text: str, start: int | None, stop: int | None, step: int | None) -> str:
    size = raw_text_letters(text)
    by = slice_step(step)
    at = slice_start(start, by, size)
    return str_cut(text, at, slice_count(at, slice_stop(stop, by, size), by), by)


END: int = 9223372036854775807


def str_find(text: str, part: str, start: int | None = None, stop: int | None = None) -> int:
    return str_first(text, part, 0 if start is None else start, END if stop is None else stop)


def str_rfind(text: str, part: str, start: int | None = None, stop: int | None = None) -> int:
    return str_last(text, part, 0 if start is None else start, END if stop is None else stop)


def str_index(text: str, part: str, start: int | None = None, stop: int | None = None) -> int:
    at = str_first(text, part, 0 if start is None else start, END if stop is None else stop)
    if at < 0:
        raise ValueError("substring not found")
    return at


def str_replace(text: str, old: str, new: str, count: int = -1) -> str:
    return str_replaced(text, old, count, new)


def str_strip__0(text: str) -> str:
    return str_stripped(text, "", 7)


def str_strip__1(text: str, letters: str | None) -> str:
    return str_stripped(text, "", 7) if letters is None else str_stripped(text, letters, 3)


def str_lstrip__0(text: str) -> str:
    return str_stripped(text, "", 5)


def str_lstrip__1(text: str, letters: str | None) -> str:
    return str_stripped(text, "", 5) if letters is None else str_stripped(text, letters, 1)


def str_rstrip__0(text: str) -> str:
    return str_stripped(text, "", 6)


def str_rstrip__1(text: str, letters: str | None) -> str:
    return str_stripped(text, "", 6) if letters is None else str_stripped(text, letters, 2)


def str_upper(text: str) -> str:
    return str_cased(text, 0)


def str_lower(text: str) -> str:
    return str_cased(text, 1)


def str_casefold(text: str) -> str:
    return str_cased(text, 5)


def str_title(text: str) -> str:
    return str_cased(text, 2)


def str_capitalize(text: str) -> str:
    return str_cased(text, 3)


def str_swapcase(text: str) -> str:
    return str_cased(text, 4)


def str_isdigit(text: str) -> bool:
    if raw_text_bytes(text) == 1:
        byte = raw_text_byte(text, 0)
        return 48 <= byte <= 57
    return str_is(text, 0)


def str_isdecimal(text: str) -> bool:
    return str_is(text, 8)


def str_isnumeric(text: str) -> bool:
    return str_is(text, 9)


def str_isalpha(text: str) -> bool:
    if raw_text_bytes(text) == 1:
        byte = raw_text_byte(text, 0)
        return 65 <= byte <= 90 or 97 <= byte <= 122
    return str_is(text, 1)


def str_isalnum(text: str) -> bool:
    if raw_text_bytes(text) == 1:
        byte = raw_text_byte(text, 0)
        return 48 <= byte <= 57 or 65 <= byte <= 90 or 97 <= byte <= 122
    return str_is(text, 2)


def str_isspace(text: str) -> bool:
    if raw_text_bytes(text) == 1:
        byte = raw_text_byte(text, 0)
        return 9 <= byte <= 13 or 28 <= byte <= 32
    return str_is(text, 3)


def str_isupper(text: str) -> bool:
    return str_is(text, 4)


def str_islower(text: str) -> bool:
    return str_is(text, 5)


def str_isascii(text: str) -> bool:
    return str_is(text, 6)


def str_isidentifier(text: str) -> bool:
    return str_is(text, 7)


def str_removeprefix(text: str, part: str) -> str:
    return byte_cut(text, raw_text_bytes(part), raw_text_bytes(text)) if str_stands(text, part, 0) else text


def str_removesuffix(text: str, part: str) -> str:
    if part == "" or not stands_at(text, part, 0, raw_text_bytes(text), True):
        return text
    return byte_cut(text, 0, raw_text_bytes(text) - raw_text_bytes(part))


def filled(fill: str, count: int) -> str:
    if raw_text_letters(fill) != 1:
        raise TypeError("The fill character must be exactly one character long")
    return str_times(fill, count)


def str_ljust(text: str, width: int, fill: str = " ") -> str:
    return text + filled(fill, width - raw_text_letters(text))


def str_rjust(text: str, width: int, fill: str = " ") -> str:
    return filled(fill, width - raw_text_letters(text)) + text


def str_center(text: str, width: int, fill: str = " ") -> str:
    more = max(width - raw_text_letters(text), 0)
    left = more // 2 + (more & width & 1)
    return filled(fill, left) + text + filled(fill, more - left)


def str_zfill(text: str, width: int) -> str:
    zeros = str_times("0", width - raw_text_letters(text))
    if str_stands(text, "-", 0) or str_stands(text, "+", 0):
        return byte_cut(text, 0, 1) + zeros + byte_cut(text, 1, raw_text_bytes(text))
    return zeros + text


def str_join(between: str, parts: list[str]) -> str:
    size = 0
    for part in parts:
        size += raw_text_bytes(part) + raw_text_bytes(between)
    maker = TextMaker()
    maker.reserve(size)
    is_first = True
    for part in parts:
        if not is_first:
            maker.add(between)
        is_first = False
        maker.add(part)
    return maker.done()


def str_split__0(text: str) -> list[str]:
    return words(text, -1)


def space_from(text: str, start: int, wanted: bool) -> int: ...


def words(text: str, most: int) -> list[str]:
    made: list[str] = []
    size = raw_text_bytes(text)
    at = space_from(text, 0, False)
    while at < size:
        if len(made) == most:
            made.append(byte_cut(text, at, size))
            return made
        end = space_from(text, at, True)
        made.append(byte_cut(text, at, end))
        at = space_from(text, end, False)
    return made


def str_split(text: str, sep: str | None = None, maxsplit: int = -1) -> list[str]:
    if sep is None:
        return words(text, maxsplit)
    if sep == "":
        raise ValueError("empty separator")
    made: list[str] = []
    start = 0
    while len(made) != maxsplit:
        at = byte_seek(text, sep, start)
        if at < 0:
            break
        made.append(byte_cut(text, start, at))
        start = at + raw_text_bytes(sep)
    made.append(byte_cut(text, start, raw_text_bytes(text)))
    return made


def line_end(text: str, at: int, size: int) -> int:
    byte = raw_text_byte(text, at)
    if byte > 30:
        if byte == 194:
            return at + 2 if raw_text_byte(text, at + 1) == 133 else 0
        if byte == 226 and raw_text_byte(text, at + 1) == 128:
            return at + 3 if 168 <= raw_text_byte(text, at + 2) <= 169 else 0
        return 0
    if byte == 13 and at + 1 < size and raw_text_byte(text, at + 1) == 10:
        return at + 2
    return at + 1 if 10 <= byte <= 13 or byte >= 28 else 0


def str_splitlines(text: str, keepends: bool = False) -> list[str]:
    made: list[str] = []
    start = 0
    at = 0
    size = raw_text_bytes(text)
    while at < size:
        end = line_end(text, at, size)
        if end == 0:
            at += 1
            continue
        made.append(byte_cut(text, start, end if keepends else at))
        start = end
        at = end
    if start < size:
        made.append(byte_cut(text, start, size))
    return made


def str_partition(text: str, sep: str) -> tuple[str, str, str]:
    at = byte_seek(text, sep, 0)
    if at < 0:
        return text, "", ""
    return byte_cut(text, 0, at), sep, byte_cut(text, at + raw_text_bytes(sep), raw_text_bytes(text))


def ord_str(text: str) -> int:
    size = raw_text_letters(text)
    if size != 1:
        raise TypeError(f"ord() expected a character, but string of length {size} found")
    return letter_number(text)


def chr_int(number: int) -> str:
    if number < 0 or number > 1114111:
        raise ValueError("chr() arg not in range(0x110000)")
    if 0xD800 <= number <= 0xDFFF:
        raise ValueError("chr() arg is a surrogate, which no text holds")
    return number_letter(number)


@inner
def str_to_int(text: str, base: int) -> int:
    state = int_state(text, base)
    if state == 1:
        raise ValueError(f"invalid literal for int() with base {base}: {text!r}")
    if state == 2:
        raise OverflowError("int() result does not fit in 64 bits")
    if state == 3:
        raise ValueError("int() base must be >= 2 and <= 36, or 0")
    if state > 3:
        raise ValueError(
            f"Exceeds the limit (4300 digits) for integer string conversion: value has {state} digits; "
            "use sys.set_int_max_str_digits() to increase the limit"
        )
    return int_read(text, base)


@inner
def str_to_float(text: str) -> float:
    if not is_float(text):
        raise ValueError(f"could not convert string to float: {text!r}")
    return float_read(text)


def hex_int(n: int) -> str:
    return int_formatted(n, "#x")


def bin_int(n: int) -> str:
    return int_formatted(n, "#b")


def oct_int(n: int) -> str:
    return int_formatted(n, "#o")


def str_letters(text: str) -> list[str]:
    return [letter for letter in text]
