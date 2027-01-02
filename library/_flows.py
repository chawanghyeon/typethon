from typing import Self

from _digests import Octets, octets
from typethon import inout

__all__ = ["Flow", "adler32", "crc32", "error", "failed", "flow_version", "packing", "unpacking"]


class error(Exception):
    pass


def flow_start(packs: bool, plan: Raw[int]) -> int: ...


def flow_words(of: int, words: str) -> int: ...


def flow_step(of: int, data: str, flush: int, most: int) -> str: ...


def flow_status(of: int) -> int: ...


def flow_left(of: int) -> int: ...


def flow_said(of: int) -> str: ...


def flow_twin(of: int) -> int: ...


def flow_end(of: int) -> None: ...


def flow_version() -> str: ...


def sum_crc32(data: str, before: int) -> int: ...


def sum_adler32(data: str, before: int) -> int: ...


REASONS = {-5: "incomplete or truncated stream", -2: "inconsistent stream state", -3: "invalid input data"}


def failed(status: int, said: str, doing: str) -> error:
    text = said if said != "" else REASONS.get(status, "")
    return error(f"Error {status} {doing}" + (f": {text}" if text != "" else ""))


class Flow:
    def __init__(self, packs: bool, level: int, window: int, memory: int, strategy: int) -> None:
        plan: Raw[int] = raw_new(5)
        for at, part in enumerate((level, window, memory, strategy)):
            raw_put(plan, at, part)
        self.spot: int = flow_start(packs, plan)
        self.code: int = raw_at(plan, 4)
        raw_free(plan)

    def __del__(self: inout[Self]) -> None:
        if self.spot != 0:
            flow_end(self.spot)

    def step(self: inout[Self], data: bytes, flush: int, most: int) -> bytes:
        return bytes(flow_step(self.spot, data.held, flush, most))

    @property
    def status(self) -> int:
        return flow_status(self.spot)

    @property
    def left(self) -> int:
        return flow_left(self.spot)

    def words(self: inout[Self], words: bytes) -> int:
        return flow_words(self.spot, words.held)

    def wrong(self, doing: str) -> error:
        return failed(self.status, flow_said(self.spot), doing)

    def taken(self: inout[Self], other: Flow) -> None:
        if self.spot != 0:
            flow_end(self.spot)
        self.spot = flow_twin(other.spot)


def packing(level: int, wbits: int, memory: int, strategy: int, lack: str) -> Flow:
    flow = Flow(True, level, wbits, memory, strategy)
    if flow.code == -4:
        raise MemoryError("Out of memory while compressing data")
    if flow.code != 0:
        raise ValueError("Invalid initialization option") if lack == "" else error(lack)
    return flow


def unpacking(wbits: int, doing: str) -> Flow:
    flow = Flow(False, 0, wbits, 0, 0)
    if flow.code == -2 and doing == "":
        raise ValueError("Invalid initialization option")
    if flow.code != 0:
        raise failed(flow.code, "", "while preparing to decompress data")
    return flow


def crc32(data: Octets, value: int = 0, /) -> int:
    return sum_crc32(octets(data).held, value & 0xFFFFFFFF)


def adler32(data: Octets, value: int = 1, /) -> int:
    return sum_adler32(octets(data).held, value & 0xFFFFFFFF)
