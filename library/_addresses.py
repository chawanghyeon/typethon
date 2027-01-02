from collections.abc import Iterator

from typethon import own

PRIVATE_4 = "00000000 00001010 01111111 1010100111111110 101011000001 110000000000000000000000 1100000000000000000000001010101 110000000000000000000010 1100000010101000 110001100001001 110001100011001101100100 110010110000000001110001 1111 11111111111111111111111111111111"
SHARED_4 = "11000000000000000000000000001001 11000000000000000000000000001010"
PRIVATE_6 = "00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001 00000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000 000000000000000000000000000000000000000000000000000000000000000000000000000000001111111111111111 000000000110010011111111100110110000000000000001 0000000100000000000000000000000000000000000000000000000000000000 00100000000000010000000 00100000000000010000110110111000 0010000000000010 00111111111111110000 1111110 1111111010"
SHARED_6 = "00100000000000010000000000000001000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001 00100000000000010000000000000001000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000010 00100000000000010000000000000011 001000000000000100000000000001000000000100010010 0010000000000001000000000010 0010000000000001000000000011"
RESERVED_6 = "00000000 00000001 0000001 000001 00001 0001 010 011 100 101 110 1110 11110 111110 111111100"
WORD = 4294967295
MODULUS = 2305843009213693951
HEX_LETTERS = "0123456789ABCDEFabcdef"
Words = tuple[int, int, int, int]
Block = tuple[Words, int]


class AddressValueError(ValueError):
    pass


class NetmaskValueError(ValueError):
    pass


def ones(count: int) -> int:
    return (1 << min(max(count, 0), 32)) - 1


def low_ones(free: int) -> Words:
    return ones(free - 96), ones(free - 64), ones(free - 32), ones(free)


def united(a: Words, b: Words) -> Words:
    return a[0] | b[0], a[1] | b[1], a[2] | b[2], a[3] | b[3]


def crossed(a: Words, b: Words) -> Words:
    return a[0] ^ b[0], a[1] ^ b[1], a[2] ^ b[2], a[3] ^ b[3]


def cleared(words: Words, free: int) -> Words:
    low = low_ones(free)
    return words[0] & ~low[0], words[1] & ~low[1], words[2] & ~low[2], words[3] & ~low[3]


def net_mask(bits: int, prefix: int) -> Words:
    return crossed(low_ones(bits), low_ones(bits - prefix))


def plus(words: Words, n: int) -> tuple[int, Words]:
    high = 0 if n >= 0 else WORD
    d = words[3] + (n & WORD)
    c = words[2] + ((n >> 32) & WORD) + (d >> 32)
    b = words[1] + high + (c >> 32)
    a = words[0] + high + (b >> 32)
    return (a >> 32) - (0 if n >= 0 else 1), (a & WORD, b & WORD, c & WORD, d & WORD)


def following(words: Words) -> Words:
    return plus(words, 1)[1]


def decimal_text(carry: int, words: Words) -> str:
    left = [carry, words[0], words[1], words[2], words[3]]
    out = ""
    while sum(left) != 0:
        rest = 0
        for i in range(5):
            part = (rest << 32) | left[i]
            left[i] = part // 1000000000
            rest = part % 1000000000
        out = f"{rest:09d}{out}"
    return out.lstrip("0")


def reduced(words: Words) -> int:
    found = 0
    for word in words:
        found = (((found & 536870911) << 32) | (found >> 29)) + word
        if found >= MODULUS:
            found -= MODULUS
    return found


def ip_version(bits: int) -> int:
    return 4 if bits == 32 else 6


def moved(words: Words, n: int, bits: int) -> Words:
    over, out = plus(words, n)
    if over < 0:
        value = ((words[2] << 32) | words[3]) + n
        raise AddressValueError(f"{value} (< 0) is not permitted as an IPv{ip_version(bits)} address")
    if over > 0 or (bits == 32 and (out[0] | out[1] | out[2]) != 0):
        value_text = decimal_text(over, out)
        raise AddressValueError(f"{value_text} (>= 2**{bits}) is not permitted as an IPv{ip_version(bits)} address")
    return out


def from_int(n: int, bits: int) -> Words:
    return moved((0, 0, 0, 0), n, bits)


def from_packed(data: bytes, bits: int) -> Words:
    size = bits // 8
    if len(data) != size:
        raise AddressValueError(
            f"{data!r} (len {len(data)} != {size}) is not permitted as an IPv{ip_version(bits)} address"
        )
    parts = [int.from_bytes(data[i : i + 4], "big") for i in range(0, size, 4)]
    if bits == 32:
        return 0, 0, 0, parts[0]
    return parts[0], parts[1], parts[2], parts[3]


def packed_words(words: Words) -> bytes:
    high = words[0].to_bytes(4, "big") + words[1].to_bytes(4, "big")
    return high + words[2].to_bytes(4, "big") + words[3].to_bytes(4, "big")


def octet(text: str) -> int:
    if text == "":
        raise ValueError("Empty octet not permitted")
    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"Only decimal digits permitted in {text!r}")
    if len(text) > 3:
        raise ValueError(f"At most 3 characters permitted in {text!r}")
    if text != "0" and text[0] == "0":
        raise ValueError(f"Leading zeros are not permitted in {text!r}")
    value = int(text)
    if value > 255:
        raise ValueError(f"Octet {value} (> 255) not permitted")
    return value


def v4_value(text: str) -> int:
    if text == "":
        raise AddressValueError("Address cannot be empty")
    octets = text.split(".")
    if len(octets) != 4:
        raise AddressValueError(f"Expected 4 octets in {text!r}")
    value = 0
    try:
        for part in octets:
            value = (value << 8) | octet(part)
    except ValueError as error:
        raise AddressValueError(f"{error} in {text!r}") from None
    return value


def v4_hextets(part: str, text: str) -> list[str]:
    value = 0
    try:
        value = v4_value(part)
    except AddressValueError as error:
        raise AddressValueError(f"{error} in {text!r}") from None
    return [f"{value >> 16:x}", f"{value & 65535:x}"]


def hextet(text: str) -> int:
    if not all(c in HEX_LETTERS for c in text):
        raise ValueError(f"Only hex digits permitted in {text!r}")
    if len(text) > 4:
        raise ValueError(f"At most 4 characters permitted in {text!r}")
    return int(text, 16)


def v6_parts(text: str) -> list[str]:
    if text == "":
        raise AddressValueError("Address cannot be empty")
    if len(text) > 45:
        short = text if len(text) <= 100 else f"{text[:45]}({len(text) - 90} chars elided){text[-45:]}"
        raise AddressValueError(f"At most 45 characters expected in {short!r}")
    parts = text.split(":", 9)
    if len(parts) < 3:
        raise AddressValueError(f"At least 3 parts expected in {text!r}")
    if "." in parts[-1]:
        dotted = parts.pop()
        parts.extend(v4_hextets(dotted, text))
    if len(parts) > 9:
        raise AddressValueError(f"At most 8 colons permitted in {text!r}")
    return parts


def skipped_at(parts: list[str], text: str) -> int:
    found = -1
    for i in range(1, len(parts) - 1):
        if parts[i] == "":
            if found != -1:
                raise AddressValueError(f"At most one '::' permitted in {text!r}")
            found = i
    return found


def single_colon(end: str, text: str) -> str:
    return f"{end} ':' only permitted as part of '::' in {text!r}"


def sides(parts: list[str], text: str, skipped: int) -> tuple[int, int]:
    whole = skipped == -1
    if whole and len(parts) != 8:
        raise AddressValueError(f"Exactly 8 parts expected without '::' in {text!r}")
    high, low = (9, 1) if whole else (skipped, len(parts) - skipped - 1)
    if parts[0] == "":
        high -= 1
        if high > 0:
            raise AddressValueError(single_colon("Leading", text))
    if parts[-1] == "":
        low -= 1
        if low > 0 or whole:
            raise AddressValueError(single_colon("Trailing", text))
    if whole:
        return 8, 0
    if high + low > 7:
        raise AddressValueError(f"Expected at most 7 other parts with '::' in {text!r}")
    return high, low


def v6_words(text: str) -> Words:
    parts = v6_parts(text)
    high, low = sides(parts, text, skipped_at(parts, text))
    found: list[int] = []
    try:
        for i in range(high):
            found.append(hextet(parts[i]))
        for _ in range(8 - high - low):
            found.append(0)
        for i in range(len(parts) - low, len(parts)):
            found.append(hextet(parts[i]))
    except ValueError as error:
        raise AddressValueError(f"{error} in {text!r}") from None
    return (
        (found[0] << 16) | found[1],
        (found[2] << 16) | found[3],
        (found[4] << 16) | found[5],
        (found[6] << 16) | found[7],
    )


def text_parts(text: str, bits: int) -> tuple[Words, str | None]:
    if bits == 32:
        return (0, 0, 0, v4_value(text)), None
    address, percent, scope = text.partition("%")
    if percent == "":
        return v6_words(address), None
    if scope == "" or "%" in scope:
        raise AddressValueError(f'Invalid IPv6 address: "{text!r}"')
    return v6_words(address), scope


def address_parts(address: int | str | bytes, bits: int) -> tuple[Words, str | None]:
    if isinstance(address, int):
        return from_int(address, bits), None
    if isinstance(address, bytes):
        return from_packed(address, bits), None
    if "/" in address:
        raise AddressValueError(f"Unexpected '/' in {address!r}")
    return text_parts(address, bits)


def address_given(
    address: int | str | bytes, bits: int, words: Words | None, scope: str | None
) -> tuple[Words, str | None]:
    if words is not None:
        return words, scope
    return address_parts(address, bits)


def length_prefix(text: str, bits: int) -> int:
    if not (text.isascii() and text.isdigit()):
        return -1
    digits = text.lstrip("0")
    if len(digits) > 3:
        return -1
    value = 0 if digits == "" else int(digits)
    return value if value <= bits else -1


def mask_prefix(value: int) -> int:
    for prefix in range(33):
        if value == WORD ^ (WORD >> prefix):
            return prefix
    return -1


def dotted_prefix(text: str) -> int:
    value = 0
    try:
        value = v4_value(text)
    except AddressValueError:
        return -1
    prefix = mask_prefix(value)
    return mask_prefix(value ^ WORD) if prefix == -1 else prefix


def text_prefix(text: str, bits: int) -> int:
    prefix = length_prefix(text, bits)
    if prefix == -1 and bits == 32:
        prefix = dotted_prefix(text)
    if prefix == -1:
        raise NetmaskValueError(f"{text!r} is not a valid netmask")
    return prefix


def mask_given(mask: int | str, bits: int) -> int:
    if isinstance(mask, str):
        return text_prefix(mask, bits)
    if mask < 0 or mask > bits:
        raise NetmaskValueError(f"{mask} is not a valid netmask")
    return mask


def split_text(text: str, bits: int) -> tuple[Words, int, str | None]:
    pieces = text.split("/")
    if len(pieces) > 2:
        raise AddressValueError(f"Only one '/' permitted in {text!r}")
    words, scope = text_parts(pieces[0], bits)
    prefix = bits if len(pieces) == 1 else text_prefix(pieces[1], bits)
    return words, prefix, scope


def split_given(
    address: int | str | bytes | tuple[int | str | bytes, int | str], bits: int
) -> tuple[Words, int, str | None]:
    if isinstance(address, tuple):
        words, scope = address_parts(address[0], bits)
        return words, mask_given(address[1], bits), scope
    if isinstance(address, int):
        return from_int(address, bits), bits, None
    if isinstance(address, bytes):
        return from_packed(address, bits), bits, None
    return split_text(address, bits)


def interface_given(
    address: int | str | bytes | tuple[int | str | bytes, int | str], bits: int, words: Words | None
) -> tuple[Words, int, str | None]:
    if words is not None:
        return words, bits, None
    return split_given(address, bits)


def network_given(
    address: int | str | bytes | tuple[int | str | bytes, int | str],
    strict: bool,
    bits: int,
    made: tuple[Words, int, str | None] | None,
) -> tuple[Words, int, str | None]:
    if made is not None:
        return made
    words, prefix, scope = split_given(address, bits)
    first = cleared(words, bits - prefix)
    if first == words:
        return words, prefix, scope
    if strict:
        raise ValueError(f"{address_text(words, bits, scope)}/{prefix} has host bits set")
    return first, prefix, None


def hextets(words: Words) -> list[int]:
    out: list[int] = []
    for word in words:
        out.append(word >> 16)
        out.append(word & 65535)
    return out


def v4_text(value: int) -> str:
    return f"{value >> 24}.{(value >> 16) & 255}.{(value >> 8) & 255}.{value & 255}"


def v6_text(words: Words) -> str:
    parts = hextets(words)
    start, longest, run = 0, 0, 0
    for i in range(8):
        run = run + 1 if parts[i] == 0 else 0
        if run > longest:
            start, longest = i + 1 - run, run
    texts = [f"{part:x}" for part in parts]
    if longest < 2:
        return ":".join(texts)
    return ":".join(texts[:start]) + "::" + ":".join(texts[start + longest :])


def long_text(words: Words) -> str:
    return ":".join([f"{part:04x}" for part in hextets(words)])


def is_mapped(words: Words, bits: int) -> bool:
    return bits == 128 and words[0] == 0 and words[1] == 0 and words[2] == 65535


def bare_text(words: Words, bits: int) -> str:
    return v4_text(words[3]) if bits == 32 else v6_text(words)


def address_text(words: Words, bits: int, scope: str | None) -> str:
    text = f"::ffff:{v4_text(words[3])}" if is_mapped(words, bits) else bare_text(words, bits)
    return text if scope is None else f"{text}%{scope}"


def exploded_v6(words: Words, scope: str | None, ending: str) -> str:
    text = long_text(words)
    if is_mapped(words, 128):
        return text[:30] + v4_text(words[3])
    return f"{text}{ending}" if scope is None else f"{text}%{scope}{ending}"


def pointer_v4(text: str) -> str:
    return ".".join(text.split(".")[::-1]) + ".in-addr.arpa"


def pointer_v6(text: str) -> str:
    return ".".join([c for c in text[::-1] if c != ":"]) + ".ip6.arpa"


def address_pointer(words: Words, exploded: str) -> str:
    return pointer_v6(long_text(words) if is_mapped(words, 128) else exploded)


def digits_of(words: Words, bits: int, base: str) -> str:
    texts = [f"{word:032b}" if base == "b" else f"{word:08x}" for word in words]
    text = "".join(texts)
    size = bits if base == "b" else bits // 4
    shown = text[len(text) - size :]
    return shown.upper() if base == "X" else shown


def formatted(words: Words, bits: int, text: str, spec: str, name: str) -> str:
    if spec == "" or spec.endswith("s"):
        return f"{text:{spec}}"
    base, options = spec[-1], spec[:-1]
    if base not in "xbnX" or options not in ("", "#", "_", "#_"):
        raise TypeError(f"unsupported format string passed to {name}.__format__")
    if base == "n":
        base = "b" if bits == 32 else "x"
    digits = digits_of(words, bits, base)
    if options.endswith("_"):
        digits = "_".join([digits[i : i + 4] for i in range(0, len(digits), 4)])
    return f"0{base}{digits}" if options.startswith("#") else digits


def binary(words: Words, bits: int) -> str:
    return digits_of(words, bits, "b")


def within(digits: str, blocks: str) -> bool:
    return any(digits.startswith(block) for block in blocks.split())


def both_within(first: str, last: str, blocks: str) -> bool:
    return any(first.startswith(block) and last.startswith(block) for block in blocks.split())


def as_v4(words: Words, bits: int) -> bool:
    return bits == 32 or is_mapped(words, bits)


def multicast(words: Words, bits: int) -> bool:
    return words[3] >> 28 == 14 if as_v4(words, bits) else words[0] >> 24 == 255


def reserved(words: Words, bits: int) -> bool:
    return words[3] >> 28 == 15 if as_v4(words, bits) else within(binary(words, bits), RESERVED_6)


def link_local(words: Words, bits: int) -> bool:
    return words[3] >> 16 == 0xA9FE if as_v4(words, bits) else words[0] >> 22 == 0x3FA


def site_local(words: Words) -> bool:
    return words[0] >> 22 == 0x3FB


def loopback(words: Words, bits: int) -> bool:
    return words[3] >> 24 == 127 if as_v4(words, bits) else words == (0, 0, 0, 1)


def unspecified(words: Words, bits: int) -> bool:
    return words[3] == 0 if as_v4(words, bits) else words == (0, 0, 0, 0)


def private(words: Words, bits: int) -> bool:
    if as_v4(words, bits):
        digits = binary(words, 32)
        return within(digits, PRIVATE_4) and not within(digits, SHARED_4)
    digits = binary(words, 128)
    return within(digits, PRIVATE_6) and not within(digits, SHARED_6)


def private_block(first: Words, last: Words, bits: int) -> bool:
    start, end = binary(first, bits), binary(last, bits)
    if bits == 32:
        return both_within(start, end, PRIVATE_4) and not within(start, SHARED_4) and not within(end, SHARED_4)
    return both_within(start, end, PRIVATE_6) and not within(start, SHARED_6) and not within(end, SHARED_6)


def carrier(words: Words) -> bool:
    return words[3] >> 22 == 401


def fitting(first: Words, last: Words, bits: int) -> int:
    free = 0
    while free < bits and cleared(first, free + 1) == first and united(first, low_ones(free + 1)) <= last:
        free += 1
    return free


def blocks_between(first: Words, last: Words, bits: int) -> list[Block]:
    out: list[Block] = []
    start = first
    while True:
        free = fitting(start, last, bits)
        out.append((start, bits - free))
        end = united(start, low_ones(free))
        if end == last:
            return out
        start = following(end)


def address_blocks(found: list[Words], bits: int) -> list[Block]:
    out: list[Block] = []
    ordered = sorted(set(found))
    start = 0
    for i in range(1, len(ordered) + 1):
        if i == len(ordered) or ordered[i] != following(ordered[i - 1]):
            out.extend(blocks_between(ordered[start], ordered[i - 1], bits))
            start = i
    return out


def merged_blocks(waiting: own[list[Block]], bits: int) -> list[Block]:
    halves: dict[Block, Block] = {}
    while len(waiting) > 0:
        block = waiting.pop()
        wider = max(block[1] - 1, 0)
        above = (cleared(block[0], bits - wider), wider)
        other = halves.get(above)
        if other is None:
            halves[above] = block
        elif other != block:
            del halves[above]
            waiting.append(above)
    return sorted(halves.values())


def collapsed(blocks: list[Block], bits: int) -> list[Block]:
    waiting = address_blocks([first for first, prefix in blocks if prefix == bits], bits)
    waiting.extend([block for block in blocks if block[1] != bits])
    out: list[Block] = []
    reached = (0, 0, 0, 0)
    for first, prefix in merged_blocks(waiting, bits):
        last = united(first, low_ones(bits - prefix))
        if len(out) == 0 or last > reached:
            out.append((first, prefix))
            reached = last
    return out


def starts(first: Words, last: Words, free: int) -> Iterator[Words]:
    start = first
    end = united(start, low_ones(free))
    while end != last:
        yield start
        start = following(end)
        end = united(start, low_ones(free))
    yield start


def host_range(first: Words, last: Words, bits: int) -> tuple[Words, Words]:
    if last == first or last == following(first):
        return first, last
    return following(first), plus(last, -1)[1] if bits == 32 else last


__all__ = [
    "AddressValueError",
    "Block",
    "HEX_LETTERS",
    "MODULUS",
    "NetmaskValueError",
    "PRIVATE_4",
    "PRIVATE_6",
    "RESERVED_6",
    "SHARED_4",
    "SHARED_6",
    "WORD",
    "Words",
    "address_blocks",
    "address_given",
    "address_parts",
    "address_pointer",
    "address_text",
    "as_v4",
    "bare_text",
    "binary",
    "blocks_between",
    "both_within",
    "carrier",
    "cleared",
    "collapsed",
    "crossed",
    "decimal_text",
    "digits_of",
    "dotted_prefix",
    "exploded_v6",
    "fitting",
    "following",
    "formatted",
    "from_int",
    "from_packed",
    "hextet",
    "hextets",
    "host_range",
    "interface_given",
    "ip_version",
    "is_mapped",
    "length_prefix",
    "link_local",
    "long_text",
    "loopback",
    "low_ones",
    "mask_given",
    "mask_prefix",
    "merged_blocks",
    "moved",
    "multicast",
    "net_mask",
    "network_given",
    "octet",
    "ones",
    "packed_words",
    "plus",
    "pointer_v4",
    "pointer_v6",
    "private",
    "private_block",
    "reduced",
    "reserved",
    "sides",
    "single_colon",
    "site_local",
    "skipped_at",
    "split_given",
    "split_text",
    "starts",
    "text_parts",
    "text_prefix",
    "united",
    "unspecified",
    "v4_hextets",
    "v4_text",
    "v4_value",
    "v6_parts",
    "v6_text",
    "v6_words",
    "within",
]
