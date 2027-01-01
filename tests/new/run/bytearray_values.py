from copy import deepcopy
from dataclasses import dataclass, field

TABLE = bytearray(b"abc")
BUFFERS: list[bytearray] = [bytearray(2), bytearray()]


@dataclass
class Packet:
    body: bytearray = field(default_factory=bytearray)
    other: bytearray | None = None


def push(n: int) -> None:
    global TABLE
    TABLE.append(n)


def joined(parts: list[bytes]) -> bytes:
    out = bytearray()
    for part in parts:
        out += part
        out.append(0x2C)
    return bytes(out)


def sliced() -> None:
    print(bytes([1, 2]), bytearray([]), bytes([]), bytes(x for x in (1, 2)), bytearray({3: 1}), bytearray("a", encoding="ascii", errors="strict"))
    b = bytearray(b"abcdefghij")
    del b[1:9:3]
    print(b)
    del b[8:1:-2]
    print(b)
    b[5:2] = b"xx"
    print(b)
    b.extend(reversed(b"ab"))
    b.extend([x for x in range(3)])
    b.extend({1: 2}.keys())
    print(b)


def main() -> None:
    sliced()
    push(100)
    print(TABLE, BUFFERS)
    p = Packet()
    p.body += b"xy"
    q = deepcopy(p)
    q.body[0] = 65
    print(p, q, p == q)
    p.other = bytearray(b"z")
    if p.other is not None:
        p.other.extend(b + 1 for b in b"ab")
    print(p.other, joined([b"a", b"bc"]))
    buf = bytearray(1)
    for i in range(1000):
        buf.append(i % 256)
    print(len(buf), buf[999], sum(buf), hash(bytes(buf)) == hash(bytes(buf)))
    held = bytes(buf)
    buf[0] = 9
    print(held[0], buf[0], bytes(buf) == held, max(buf, default=0))
    one = bytearray(b"a")
    s = one.decode()
    one[0] = 98
    print(s, one, one.split(b"x"), {"k": one.decode()})
    first, second = bytearray(b"ab")
    print(first, second, list(zip(one, b"ab")), [*one], tuple(one), set(one), int(bytearray(b"12")), float(bytearray(b"1.5")))
    print(type(one).__name__, one is not None, f"{one!r:>20}|")
    match first:
        case _:
            print("a")
    x: bytes | bytearray = bytearray(b"q")
    if isinstance(x, bytearray):
        x.append(1)
    print(x, len(x))
    data = bytearray(b"hello world")
    data[0:5] = b"HE"
    data[1:1] = bytearray(b"--")
    data[2] += 1
    del data[-1]
    data *= 2
    print(data, data[::2], data.count(b"o"), data.index(ord("E")))
    small = bytearray(b"ab")

    print(small)


if __name__ == "__main__":
    main()
