import base64
import zlib


class Packet:
    def __init__(self, body: bytes, tags: frozenset[str] = frozenset()) -> None:
        self.body: bytes = body
        self.tags: frozenset[str] = tags

    def sized(self) -> int:
        return len(self.body)


def flipped(data: bytes) -> bytes:
    return data[::-1]


def packed(data: bytes) -> bytes:
    small: bytes = zlib.compress(data * 50)
    whole: bytes = zlib.decompress(small)
    print(len(small) < len(whole), whole[:4], whole == data * 50)
    return base64.b64encode(data)


def either(data: bytes | str | None) -> str:
    if data is None:
        return "nothing"
    return f"text {data}" if isinstance(data, str) else f"bytes {data!r} {len(data)}"


def joined(parts: list[bytes], names: dict[bytes, int]) -> tuple[bytes, list[bytes]]:
    return b"-".join(parts), [name * count for name, count in names.items()]


def common(one: frozenset[int], other: frozenset[int]) -> frozenset[int]:
    return one & other


def chunks(data: bytes, size: int) -> list[bytes]:
    return [data[at : at + size] for at in range(0, len(data), size)]
