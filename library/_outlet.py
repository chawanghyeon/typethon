from typing import Self

from typethon import inout

__all__ = ["Outlet"]


class Outlet:
    def __init__(self, sink: int) -> None:
        self.sink: int = sink
        sink_hold(sink, 1)

    def put(self, text: str) -> None:
        stream = 2 if self.sink == -2 else 1
        stream_write(stream, self.sink, text)
        if sink_missed(self.sink):
            raise ValueError("I/O operation on closed file")

    def __del__(self: inout[Self]) -> None:
        sink_hold(self.sink, -1)
