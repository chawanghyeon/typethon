def taken_apart(x: float) -> tuple[float, int]:
    if x == 0.0:
        return x, 0
    power = 0
    while abs(x) >= 2.0:
        x /= 2.0
        power += 1
    while abs(x) < 1.0 and power > -1022:
        x *= 2.0
        power -= 1
    return x, power


def scaled(x: float, power: int) -> float:
    while power > 0:
        by = min(power, 1000)
        x *= 2.0**by
        power -= by
    while power < 0:
        by = min(-power, 1000)
        x /= 2.0**by
        power += by
    return x


def float_hex(x: float) -> str:
    if x - x != 0.0:
        return str(x)
    sign = "-" if str(x).startswith("-") else ""
    if x == 0.0:
        return f"{sign}0x0.0p+0"
    part, power = taken_apart(abs(x))
    whole = int(part)
    part -= whole
    digits = f"{int(part * 4503599627370496.0):013x}"
    shown = f"+{power}" if power >= 0 else f"{power}"
    return f"{sign}0x{whole}.{digits}p{shown}"


def float_as_integer_ratio(x: float) -> tuple[int, int]:
    if x != x:
        raise ValueError("cannot convert NaN to integer ratio")
    if x - x != 0.0:
        raise OverflowError("cannot convert Infinity to integer ratio")
    below = 1
    while int(x) != x:
        x *= 2.0
        below *= 2
    return int(x), below


def rounded_half(number: int, shift: int) -> int:
    if shift <= 0:
        return number
    if shift > 62:
        return 0
    whole = number >> shift
    rest = number - (whole << shift)
    half = 1 << (shift - 1)
    return whole + 1 if rest > half or rest == half and whole % 2 == 1 else whole


def hex_error() -> ValueError:
    return ValueError("invalid hexadecimal floating-point string")


def power_read(text: str) -> int:
    digits = text[1:] if text[:1] in ("+", "-") else text
    if digits == "" or not digits.isascii() or not digits.isdigit():
        raise hex_error()
    power = int(digits) if len(digits) < 18 else 1000000000000000
    return -power if text[0] == "-" else power


def float_of_fromhex(text: str) -> float:
    text = text.strip().lower()
    is_negative = text.startswith("-")
    if text.startswith(("+", "-")):
        text = text[1:]
    if text in ("inf", "infinity", "nan"):
        return -float(text) if is_negative else float(text)
    text = text.removeprefix("0x")
    digits, mark, after = text.partition("p")
    power = power_read(after) if mark != "" else 0
    whole, _, part = digits.partition(".")
    if whole + part == "":
        raise hex_error()
    number = 0
    taken = 0
    power -= 4 * len(part)
    letters = (whole + part).lstrip("0")
    for letter in letters:
        digit = "0123456789abcdef".find(letter)
        if digit < 0:
            raise hex_error()
        if taken < 15:
            number = number * 16 + digit
            taken += 1
            continue
        power += 4
        if digit > 0:
            number |= 1
    lowest = max(power + number.bit_length() - 53, -1074)
    if lowest > power:
        number = rounded_half(number, lowest - power)
        power = lowest
    if number > 0 and power + number.bit_length() > 1024:
        raise OverflowError("hexadecimal value too large to represent as a float")
    made = scaled(float(number), power) if number > 0 else 0.0
    return -made if is_negative else made


def int_of_from_bytes(bytes: bytes | bytearray, byteorder: str = "big", signed: bool = False) -> int:
    data = bytes_seen(bytes)
    is_big = byteorder == "big"
    if not is_big and byteorder != "little":
        raise ValueError("byteorder must be either 'little' or 'big'")
    size = len(data)
    if size == 0:
        return 0
    at, by = (0, 1) if is_big else (size - 1, -1)
    number = -1 if signed and raw_text_byte(data.held, at) >= 128 else 0
    for _ in range(size):
        number = number * 256 + raw_text_byte(data.held, at)
        at += by
    return number
