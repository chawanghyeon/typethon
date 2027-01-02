from collections.abc import Iterator
from contextlib import contextmanager
from typing import Self

from typethon import inout

__all__ = ["redirect_stderr", "redirect_stdout"]


class Redirected:
    def __init__(self, stream: int, sink: int) -> None:
        self.stream: int = stream
        self.sink: int = sink
        self.before: int = sink_now(stream)
        sink_hold(self.before, 1)
        sink_hold(sink, 1)
        sink_put(stream, sink)

    def end(self: inout[Self]) -> None:
        sink_put(self.stream, self.before)
        is_missed = sink_missed(self.sink)
        sink_hold(self.before, -1)
        sink_hold(self.sink, -1)
        if is_missed:
            raise ValueError("I/O operation on closed file")


@contextmanager
@lets_go
def redirect_stdout[T](new_target: inout[T]) -> Iterator[T]:
    redirected = Redirected(1, new_target.sunk())
    try:
        yield new_target
    finally:
        redirected.end()


@contextmanager
@lets_go
def redirect_stderr[T](new_target: inout[T]) -> Iterator[T]:
    redirected = Redirected(2, new_target.sunk())
    try:
        yield new_target
    finally:
        redirected.end()
