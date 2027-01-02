import sys
from collections.abc import Callable, Generator
from time import monotonic
from typing import Self

from _streams import StreamReaderProtocol, Transport, pipe_connected
from _loop import READS, Hearer, Task, create_task, is_running, sleep, unwatch, watch
from traceback import format_exception
from typethon import inout, own

__all__ = ["AbstractEventLoop", "Handle", "TimerHandle", "get_event_loop", "get_running_loop"]


def signal_file(number: int, before: Raw[int]) -> int: ...


def signal_taken(file: int) -> bool: ...


def signal_left(number: int, before: int) -> int: ...


def said(what: str, error: Exception) -> None:
    sys.stdout.flush()
    sys.stderr.write(f"{what}\n{''.join(format_exception(error))}")


class Listener(Hearer):
    def __init__(self, signal: int, callback: own[Callable[[], None]]) -> None:
        self.signal: int = signal
        self.callback: Callable[[], None] = callback
        before: Raw[int] = raw_new(1)
        raw_put(before, 0, 0)
        self.file: int = signal_file(signal, before)
        self.before: int = raw_at(before, 0)
        raw_free(before)

    def __del__(self: inout[Self]) -> None:
        if self.file >= 0:
            signal_left(self.signal, self.before)
            file_close(self.file)

    def heard(self: inout[Self], bits: int) -> bool:
        while signal_taken(self.file):
            try:
                self.callback()
            except Exception as error:
                said(f"Exception in callback of signal {self.signal}", error)
        return True


class Heard:
    def __init__(self) -> None:
        self.numbers: dict[int, int] = {}


HEARD: Heard = Heard()


def signal_checked(sig: int) -> None:
    if sig < 1 or sig > (31 if sys.platform == "darwin" else 64) or sig in (32, 33):
        raise ValueError(f"invalid signal number {sig}")


async def called(callback: own[Callable[[], None]], delay: float) -> None:
    if delay > 0.0:
        await sleep(delay)
    try:
        callback()
    except Exception as error:
        said("Exception in callback", error)


@handle
class Handle:
    def __init__(self, task: Task[None], at: float) -> None:
        self.task: Task[None] = task
        self.at: float = at

    def cancel(self) -> None:
        self.task.cancel()

    def cancelled(self) -> bool:
        return self.task.cancelled() or self.task.cancelling() > 0

    def when(self) -> float:
        return self.at


TimerHandle = Handle


@handle
class AbstractEventLoop:
    def __init__(self, number: int) -> None:
        self.number: int = number

    def is_running(self) -> bool:
        return is_running() == self.number

    def is_closed(self) -> bool:
        return is_running() != self.number

    def time(self) -> float:
        return monotonic()

    def create_task[T](self, coro: own[Generator[None, None, T]], *, name: str | None = None) -> Task[T]:
        return create_task(coro)

    def call_later(self, delay: int | float, callback: own[Callable[[], None]]) -> Handle:
        wait = float(delay)
        return Handle(create_task(called(callback, wait)), monotonic() + wait)

    def call_later__3[A](self, delay: int | float, callback: own[Callable[[A], None]], a: own[A]) -> Handle:
        return self.call_later(delay, lambda: callback(a))

    def call_later__4[A, B](
        self, delay: int | float, callback: own[Callable[[A, B], None]], a: own[A], b: own[B]
    ) -> Handle:
        return self.call_later(delay, lambda: callback(a, b))

    def call_at(self, when: int | float, callback: own[Callable[[], None]]) -> Handle:
        return self.call_later(when - monotonic(), callback)

    def call_soon(self, callback: own[Callable[[], None]]) -> Handle:
        return self.call_later(0, callback)

    def call_soon__2[A](self, callback: own[Callable[[A], None]], a: own[A]) -> Handle:
        return self.call_later(0, lambda: callback(a))

    def call_soon__3[A, B](self, callback: own[Callable[[A, B], None]], a: own[A], b: own[B]) -> Handle:
        return self.call_later(0, lambda: callback(a, b))

    async def connect_read_pipe(
        self, protocol_factory: Callable[[], StreamReaderProtocol], pipe: TextIO | BinaryIO
    ) -> tuple[Transport, StreamReaderProtocol]:
        protocol = protocol_factory()
        transport = pipe_connected(protocol, pipe.fileno())
        await sleep(0)
        return transport, protocol

    def add_signal_handler(self, sig: int, callback: own[Callable[[], None]]) -> None:
        signal_checked(sig)
        self.remove_signal_handler(sig)
        made = Listener(sig, callback)
        file = made.file
        if file == -22:
            raise RuntimeError(f"sig {sig} cannot be caught")
        done(file)
        HEARD.numbers[sig] = watch(file, READS, made)

    def add_signal_handler__3[A](self, sig: int, callback: own[Callable[[A], None]], a: own[A]) -> None:
        self.add_signal_handler(sig, lambda: callback(a))

    def add_signal_handler__4[A, B](
        self, sig: int, callback: own[Callable[[A, B], None]], a: own[A], b: own[B]
    ) -> None:
        self.add_signal_handler(sig, lambda: callback(a, b))

    def remove_signal_handler(self, sig: int) -> bool:
        signal_checked(sig)
        number = HEARD.numbers.pop(sig, None)
        if number is None:
            return False
        unwatch(number)
        return True


def get_running_loop() -> AbstractEventLoop:
    number = is_running()
    if number == 0:
        raise RuntimeError("no running event loop")
    return AbstractEventLoop(number)


def get_event_loop() -> AbstractEventLoop:
    number = is_running()
    if number == 0:
        raise RuntimeError("There is no current event loop in thread 'MainThread'.")
    return AbstractEventLoop(number)
