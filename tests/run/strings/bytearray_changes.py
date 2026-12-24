import copy
import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field

from typethon import inout, own


@dataclass
class Frame:
    kind: int
    body: bytearray = field(default_factory=bytearray)

    def push(self: inout["Frame"], text: str) -> None:
        self.body += text.encode()
        self.body.append(0)


class Reader:
    def __init__(self, data: own[bytearray]) -> None:
        self.data: bytearray = data

    def line(self: inout["Reader"]) -> bytes | None:
        end = self.data.find(b"\n")
        if end < 0:
            return None
        found = bytes(self.data[:end])
        del self.data[: end + 1]
        return found


def tried(change: Callable[[], None]) -> None:
    try:
        change()
        print("no error")
    except (ValueError, IndexError) as err:
        print(type(err).__name__, err)


def made() -> None:
    print(bytearray(), bytearray(3), bytearray(b"it's"), bytearray([1, 2, 255]), bytearray("né", "utf-8"))
    print(bytearray(range(5)), bytearray(i * i for i in range(5)), bytearray({7}), bytearray((8, 9)))
    print(bytearray("aé", "ascii", "replace"), bytearray.fromhex("00ff 41"), bytearray(bytearray(b"twice")))
    tried(lambda: print(bytearray(-1)))
    tried(lambda: print(bytearray([1, 256])))


def stored() -> None:
    buf = bytearray(b"abcdef")
    buf[0] = 65
    buf[-1] = 90
    buf[1] += 1
    buf[2] ^= 0xFF
    print(buf, buf[0], buf[-2], len(buf))
    buf.append(33)
    buf.extend(b"xy")
    buf.extend([1, 2])
    buf.extend(range(3))
    buf.extend(bytearray(b"zz"))
    buf += b"tail"
    buf += bytearray(b"!")
    print(buf, len(buf))
    buf.insert(0, 48)
    buf.insert(-1, 49)
    buf.insert(100, 50)
    print(buf.pop(), buf.pop(0), buf.pop(-2), buf)
    buf.remove(33)
    buf.reverse()
    print(buf)
    buf *= 2
    print(len(buf), buf * 2 == 2 * buf)
    buf.clear()
    print(buf, bool(buf), not buf)


def sliced() -> None:
    buf = bytearray(range(65, 85))
    print(buf[2:5], buf[:3], buf[-3:], buf[::4], buf[::-1], buf[15:2:-3], buf[30:], buf[5:2])
    buf[2:5] = b"--"
    print(buf)
    buf[3:3] = b"insert"
    buf[:1] = [48, 49]
    buf[-2:] = bytearray(b"")
    print(buf)
    buf[::4] = b"*" * len(buf[::4])
    print(buf)
    del buf[::3]
    print(buf)
    del buf[0]
    del buf[-1]
    del buf[2:4]
    print(buf)
    del buf[::-2]
    print(buf)
    buf[1::2] = b""
    print(buf)
    buf[:] = b"all new"
    print(buf)


def at_index(buf: inout[bytearray], index: int) -> None:
    try:
        print(buf[index])
    except IndexError as err:
        print(err)
    try:
        buf[index] = 1
    except IndexError as err:
        print(err)
    try:
        del buf[index]
    except IndexError as err:
        print(err)
    try:
        print(buf.pop(index))
    except IndexError as err:
        print(err)


def with_value(buf: inout[bytearray], value: int) -> None:
    try:
        buf[0] = value
    except ValueError as err:
        print(err)
    try:
        buf.append(value)
    except ValueError as err:
        print(err)
    try:
        buf.extend([1, value])
    except ValueError as err:
        print(err)
    try:
        buf.insert(0, value)
    except ValueError as err:
        print(err)
    try:
        buf.remove(value)
    except ValueError as err:
        print(err)
    tried(lambda: print(value in buf))


def refused() -> None:
    buf = bytearray(b"abc")
    at_index(buf, 3)
    at_index(buf, -4)
    with_value(buf, -1)
    with_value(buf, 256)
    with_value(buf, 100)
    try:
        buf[::2] = b"abc"
    except ValueError as err:
        print(err)
    try:
        buf[::0] = b"abc"
    except ValueError as err:
        print(err)
    tried(lambda: print(bytearray().pop()))
    print(buf)


def read() -> None:
    buf = bytearray(b"  Hello, World  ")
    print(buf.strip(), buf.lstrip(), buf.rstrip(b" d"), buf.upper(), buf.lower(), buf.swapcase())
    print(buf.split(), buf.split(b","), buf.rsplit(b"o", 1), buf.split(None, 1), buf.partition(b", "))
    print(buf.replace(b"l", b"L"), buf.replace(b"l", b"", 1), buf.find(b"World"), buf.count(b"l"), buf.index(b"o"))
    print(buf.strip().startswith(b"Hello"), buf.endswith((b"d", b" ")), buf.isalpha(), buf.isascii())
    print(buf.decode(), buf.hex(), buf.hex(":"), buf.title(), buf.strip().center(21, b"*"), buf.rpartition(b"o"))
    print(bytearray(b"a\nb\r\nc").splitlines(), bytearray(b"a\nb").splitlines(True), bytearray(b"-7").zfill(5))
    print(
        bytearray(b",").join([b"a", b"b"]), bytearray(b"pre-x").removeprefix(b"pre-"), bytearray(b"a\tb").expandtabs(4)
    )
    print(buf.translate(bytes.maketrans(b"lo", b"01")), buf.translate(None, b"l"))
    print(72 in buf, b"World" in buf, bytearray(b"World") in buf, 0 in buf)
    print(sum(buf), max(buf), min(buf), sorted(buf)[:4], list(buf)[2:5], [b for b in buf if b > 110])
    for i, byte in enumerate(buf[2:4]):
        print(i, byte, chr(byte))


def compared() -> None:
    a, b = bytearray(b"abc"), bytearray(b"abd")
    print(a == b, a != b, a < b, a <= b, a > b, a >= b)
    print(a == b"abc", b"abc" == a, a != b"abc", a < b"abd", b"abd" > a, a >= b"b")
    print(a + b, a + b"x", b"x" + a, type(a).__name__)


def passed() -> None:
    buf = bytearray(b"\x01\x00\x02\x00rest")
    print(struct.unpack("<HH", buf[:4]), int.from_bytes(buf[:2], "little"), zlib.crc32(buf))
    print(bytes(buf), b"".join([bytes(buf), b"."]), b"-".join([bytes(p) for p in buf.split(b"\x00")]))
    print(f"{buf}", str(buf), repr(buf), [buf[:1]], (buf[:1], 1), {"k": buf[:1]})


def owned() -> None:
    first = bytearray(b"one")
    second = first.copy()
    third = copy.copy(first)
    second[0] = 79
    third += b"3"
    print(first, second, third)
    frame = Frame(3)
    frame.push("a")
    frame.push("b")
    print(frame, Frame(1) == Frame(1), Frame(1).body)
    reader = Reader(bytearray(b"GET /\nHost: x\nrest"))
    line = reader.line()
    while line is not None:
        print(line)
        line = reader.line()
    print(reader.data)


def sieve(n: int) -> int:
    flags = bytearray([1]) * (n + 1)
    flags[0:2] = b"\x00\x00"
    for i in range(2, int(n**0.5) + 1):
        if flags[i]:
            flags[i * i :: i] = bytearray(len(flags[i * i :: i]))
    return sum(flags)


def main() -> None:
    made()
    stored()
    sliced()
    refused()
    read()
    compared()
    passed()
    owned()
    print(sieve(1000))


if __name__ == "__main__":
    main()
