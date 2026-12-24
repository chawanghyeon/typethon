from collections.abc import Iterator
from dataclasses import dataclass


class Packet:
    def __init__(self, kind: int, body: bytes) -> None:
        self.kind: int = kind
        self.body: bytes = body

    def __bytes__(self) -> bytes:
        return bytes([self.kind, len(self.body)]) + self.body

    def __len__(self) -> int:
        return 2 + len(self.body)


class Signed(Packet):
    def __bytes__(self) -> bytes:
        return super().__bytes__() + b"!"


@dataclass
class Raw:
    data: bytes

    def __bytes__(self) -> bytes:
        return self.data

    def __iter__(self) -> Iterator[int]:
        yield from range(3)


class Broken:
    def __init__(self, why: str) -> None:
        self.why: str = why

    def __bytes__(self) -> bytes:
        raise ValueError(self.why)


def main() -> None:
    packet = Packet(1, b"abc")
    print(bytes(packet), len(packet), packet.__bytes__(), packet.body)
    sent: list[Packet] = [packet, Signed(2, b""), Packet(3, b"\xff")]
    print(b"|".join([bytes(p) for p in sent]))
    raw = Raw(b"held")
    print(bytes(raw), list(raw), raw.data, bytes(Raw(b"made")).hex())
    try:
        print(bytes(Broken("no bytes")))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
