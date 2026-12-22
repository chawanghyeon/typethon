from dataclasses import dataclass

MAGIC = b"\x89PNG\r\n"
EMPTY = b""
DOUBLE = b"ab" * 2
JOINED = b"x" + b"y"


@dataclass
class Packet:
    head: bytes
    body: bytes


def frame(p: Packet) -> bytes:
    return p.head + bytes([len(p.body)]) + p.body


def wrap(body: bytes, tag: bytes = b"<>") -> bytes:
    return tag[:1] + body + tag[1:]


def pick(flag: bool) -> bytes | None:
    if flag:
        return b"yes"
    return None


def repeat(items: list[bytes], times: int) -> list[bytes]:
    out: list[bytes] = []
    for _ in range(times):
        for item in items:
            out.append(item)
    return out


def main() -> None:
    packets = [Packet(b"\x01", b"ab"), Packet(b"\x02", bytes(3))]
    packets[0].body += b"!"
    wire = b""
    for p in packets:
        wire += frame(p)
    heads = [p.head for p in packets]
    first = heads[0]
    print(wire, heads, first, MAGIC, EMPTY, DOUBLE, JOINED)
    print(wrap(b"mid"), wrap(b"mid", b"[]"), repeat([b"a", b"\x00"], 2))
    for flag in [True, False]:
        r = pick(flag)
        if r is not None:
            print(r + b"!")
        else:
            print("none")
    table: dict[bytes, list[bytes]] = {}
    for key in [b"a", b"b", b"a"]:
        table.setdefault(key, []).append(key + b"1")
    print(table)
    text = "é".encode()
    print(text + text, text[0], text[1], len(text))


if __name__ == "__main__":
    main()
