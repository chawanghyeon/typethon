from _digests import ALPHABET, Octets, ascii_octets, encoded, octets

__all__ = [
    "Error",
    "Incomplete",
    "a2b_base64",
    "a2b_hex",
    "b2a_base64",
    "b2a_hex",
    "crc32",
    "crc_hqx",
    "hexlify",
    "unhexlify",
]
__lacks__ = {
    name: f"typethon has no `binascii.{name}`: nothing writes this form any more, so use `base64`"
    for name in ("a2b_uu", "b2a_uu", "a2b_qp", "b2a_qp")
}

TURNED = 0xEDB88320


class Error(ValueError):
    pass


class Incomplete(Exception):
    pass


def crc_row(byte: int) -> int:
    for _ in range(8):
        byte = byte >> 1 ^ (TURNED if byte & 1 else 0)
    return byte


CRC: list[int] = [crc_row(byte) for byte in range(256)]
VALUES: list[int] = [ALPHABET.find(byte) for byte in range(256)]


def hexlify(data: Octets, sep: str | bytes | None = None, bytes_per_sep: int = 1) -> bytes:
    whole = octets(data)
    if sep is None:
        return whole.hex().encode("ascii")
    if len(sep) != 1:
        raise ValueError("sep must be length 1.")
    between = ord(sep) if isinstance(sep, str) else sep[0]
    if between > 255:
        raise ValueError("sep must be ASCII.")
    return whole.hex("-", bytes_per_sep).encode("ascii").replace(b"-", bytes_from([between], "bytes"))


def b2a_hex(data: Octets, sep: str | bytes | None = None, bytes_per_sep: int = 1) -> bytes:
    return hexlify(data, sep, bytes_per_sep)


def half(byte: int) -> int:
    if 48 <= byte <= 57:
        return byte - 48
    lower = byte | 32
    if not 97 <= lower <= 102:
        raise Error("Non-hexadecimal digit found")
    return lower - 87


def unhexlify(hexstr: str | Octets, /) -> bytes:
    raw = ascii_octets(hexstr)
    if len(raw) % 2 == 1:
        raise Error("Odd-length string")
    maker = TextMaker()
    maker.reserve(len(raw) // 2)
    for at in range(0, len(raw), 2):
        maker.add_byte(half(raw[at]) * 16 + half(raw[at + 1]))
    return bytes(maker.done())


def a2b_hex(hexstr: str | Octets, /) -> bytes:
    return unhexlify(hexstr)


def b2a_base64(data: Octets, /, *, newline: bool = True) -> bytes:
    text = encoded(octets(data))
    return text + b"\n" if newline else text


def refused_padding(at: int, place: int, pads: int) -> None:
    if place == 0:
        raise Error("Leading padding not allowed" if at == 0 else "Excess padding not allowed")
    if place > 1 and place + pads > 4:
        raise Error("Excess padding not allowed")


def refused_data(place: int, pads: int) -> None:
    raise Error("Excess data after padding" if place + pads == 4 else "Discontinuous padding not allowed")


def a2b_base64(data: str | Octets, /, *, strict_mode: bool = False) -> bytes:
    raw = ascii_octets(data)
    size = len(raw)
    maker = TextMaker()
    maker.reserve(size // 4 * 3 + 3)
    held = place = pads = count = 0
    for at in range(size):
        byte = raw[at]
        if byte == 61:
            pads += 1
            if strict_mode:
                refused_padding(at, place, pads)
                if place == 1:
                    break
            continue
        value = VALUES[byte]
        if value < 0:
            if strict_mode:
                raise Error("Only base64 data is allowed")
            continue
        if strict_mode and pads > 0:
            refused_data(place, pads)
        pads = 0
        held = (held << 6 | value) & 0xFFFFFF
        count += 1
        place = (place + 1) % 4
        if place > 1:
            maker.add_byte(held >> (8 - 2 * place) & 255)
        elif place == 0:
            maker.add_byte(held & 255)
    if place == 1:
        raise Error(
            f"Invalid base64-encoded string: number of data characters ({count}) cannot be 1 more than a multiple of 4"
        )
    if place != 0 and place + pads < 4:
        raise Error("Incorrect padding")
    return bytes(maker.done())


def crc32(data: Octets, value: int = 0, /) -> int:
    total = value & 0xFFFFFFFF ^ 0xFFFFFFFF
    for byte in octets(data):
        total = total >> 8 ^ CRC[(total ^ byte) & 255]
    return total ^ 0xFFFFFFFF


def crc_hqx(data: Octets, crc: int, /) -> int:
    total = crc & 0xFFFF
    for byte in octets(data):
        mixed = (total >> 8) ^ byte
        mixed ^= mixed >> 4
        total = ((total << 8) ^ (mixed << 12) ^ (mixed << 5) ^ mixed) & 0xFFFF
    return total
