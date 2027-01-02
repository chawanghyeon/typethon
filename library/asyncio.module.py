from collections.abc import Callable, Generator
from typing import Self

from typethon import borrow, inout, own

__all__ = [
    "BoundedSemaphore",
    "CancelledError",
    "Condition",
    "Event",
    "InvalidStateError",
    "Lock",
    "Queue",
    "QueueEmpty",
    "QueueFull",
    "Semaphore",
    "Task",
    "TaskGroup",
    "TimeoutError",
    "create_task",
    "gather",
    "run",
    "sleep",
    "timeout",
    "wait_for",
]
__lacks__ = {
    "AbstractEventLoop": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "Server": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "StreamReader": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "StreamWriter": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "create_subprocess_exec": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "create_subprocess_shell": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "get_running_loop": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "open_connection": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "open_unix_connection": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "start_server": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "start_unix_server": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
    "subprocess": "an extension module runs on the event loop of Python, where typethon has no streams, processes or signal handlers yet; do this part in Python, or in a program",
}


class CancelledError(BaseException):
    pass


class InvalidStateError(Exception):
    pass


class QueueEmpty(Exception):
    pass


class QueueFull(Exception):
    pass


def own_part(name: str) -> PackageObject:
    return package_part("asyncio", "asyncio", name)


def called(name: str, args: list[PackageObject], names: str = "") -> PackageObject:
    return package_call(own_part(name), args, names)


def asked(of: PackageObject, name: str) -> PackageObject:
    return package_call(package_read(of, name), [], "")


def told(of: PackageObject, name: str) -> bool:
    return bool_of_package(asked(of, name), "bool")


def delay_of(given: int | float | None) -> PackageObject:
    if given is None:
        return package_of_none()
    if isinstance(given, int):
        return package_of_int(given)
    return package_of_float(given)


@handle
class Cell[S]:
    def __init__(self, spot: Raw[S], holders: Raw[int]) -> None:
        self.spot: Raw[S] = spot
        self.holders: Raw[int] = holders

    @inner
    def __share__(self) -> Cell[S]:
        raw_put(self.holders, 0, raw_at(self.holders, 0) + 1)
        return Cell(self.spot, self.holders)

    @inner
    def __del__(self: inout[Self]) -> None:
        left = raw_at(self.holders, 0) - 1
        raw_put(self.holders, 0, left)
        if left == 0:
            raw_drop(self.spot, 0)
            raw_free(self.spot)
            raw_free(self.holders)


def cell[S](held: own[S]) -> Cell[S]:
    spot: Raw[S] = raw_new(1)
    holders: Raw[int] = raw_new(1)
    raw_put(spot, 0, held)
    raw_put(holders, 0, 1)
    return Cell(spot, holders)


class Answer[T]:
    def __init__(self, make: own[Callable[[], T] | None]) -> None:
        self.spot: Raw[T] = raw_new(1)
        self.is_full: bool = False
        self.make: Callable[[], T] | None = make

    def __del__(self: inout[Self]) -> None:
        if self.is_full:
            raw_drop(self.spot, 0)
        raw_free(self.spot)

    def put(self: inout[Self], value: own[T]) -> None:
        raw_put(self.spot, 0, value)
        self.is_full = True

    def read(self: inout[Self]) -> T:
        make = self.make
        if make is not None and not self.is_full:
            self.put(make())
        if not self.is_full:
            raise RuntimeError("the result of this task was taken before")
        if raw_shares(self.spot):
            return raw_copy(raw_at(self.spot, 0))
        self.is_full = False
        return raw_take(self.spot, 0)


def answer_of[T]() -> Cell[Answer[T]]:
    made: Answer[T] = Answer(None)
    return cell(made)


def answering[T](frame: own[Generator[None, None, T]], answer: own[Cell[Answer[T]]]) -> Generator[PackageObject, None, PackageObject]:
    while frame.step():
        try:
            yield package(py_turn())
        except BaseException as error:
            sent = package_error(error)
            py_interrupt(sent.at)
    raw_at(answer.spot, 0).put(frame.answer())
    return package_of_none()


def coroutine[T](frame: own[Generator[None, None, T]], answer: own[Cell[Answer[T]]]) -> PackageObject:
    return outside_coroutine("coroutine", answering(frame, answer))


@handle
class Task[T]:
    def __init__(self, of: PackageObject, answer: Cell[Answer[T]]) -> None:
        self.of: PackageObject = of
        self.answer: Cell[Answer[T]] = answer

    @inner
    def __share__(self) -> Task[T]:
        return Task(self.of, self.answer)

    @inner
    @staticmethod
    def __wrap__(frame: own[Generator[None, None, T]]) -> Task[T]:
        return create_task(frame)

    @inner
    @staticmethod
    def __wrap_all__(frames: own[list[Generator[None, None, T]]]) -> list[Task[T]]:
        started: list[Task[T]] = []
        frames.reverse()
        while frames:
            frame = frames.pop()
            started.append(create_task(frame))
        return started

    def __eq__(self, other: Task[T]) -> bool:
        return package_is(self.of, other.of)

    def __await__(self) -> Generator[None, None, T]:
        yield from package_awaited(self.of)
        return self.read()

    @inner
    def read(self) -> T:
        return raw_at(self.answer.spot, 0).read()

    def done(self) -> bool:
        return told(self.of, "done")

    def cancelled(self) -> bool:
        return told(self.of, "cancelled")

    def cancel(self) -> bool:
        return told(self.of, "cancel")

    def cancelling(self) -> int:
        return int_of_package(asked(self.of, "cancelling"), "int")

    def uncancel(self) -> int:
        return int_of_package(asked(self.of, "uncancel"), "int")

    def result(self) -> T:
        asked(self.of, "result")
        return self.read()

    def exception(self) -> BaseException | None:
        error = asked(self.of, "exception")
        if package_is_kind(error, 0):
            return None
        return error_from(py_share(error.at))


def create_task[T](coro: own[Generator[None, None, T]], *, name: str | None = None) -> Task[T]:
    answer: Cell[Answer[T]] = answer_of()
    asked(own_part("get_running_loop"), "__call__")
    made = coroutine(coro, answer)
    title = package_of_none() if name is None else package_of_str(name)
    return Task(called("create_task", [made, title], "name"), answer)


@waits
def run[T](main: own[Generator[None, None, T]]) -> T:
    answer: Cell[Answer[T]] = answer_of()
    called("run", [coroutine(main, answer)])
    return raw_at(answer.spot, 0).read()


def sleep(delay: int | float) -> Generator[None, None, None]:
    yield from package_awaited(called("sleep", [delay_of(delay)]))


def sleep__2[T](delay: int | float, result: own[T]) -> Generator[None, None, T]:
    yield from sleep(delay)
    return result


def gathering[T](tasks: own[list[PackageObject]], make: own[Callable[[], T]]) -> Task[T]:
    answer: Answer[T] = Answer(make)
    return Task(called("gather", tasks), cell(answer))


def nothing() -> None:
    return None


def gather[T](*tasks: Task[T]) -> Task[list[T]]:
    return gathering([task.of for task in tasks], lambda: [task.result() for task in tasks])


def gather__only[T](*tasks: Task[T]) -> Task[None]:
    return gathering([task.of for task in tasks], nothing)


@waits_only
def gather__return_exceptions[T](*tasks: Task[T], return_exceptions: bool) -> Generator[None, None, None]:
    given = [task.of for task in tasks]
    given.append(package_of_bool(return_exceptions))
    yield from package_awaited(called("gather", given, "return_exceptions"))


@unpacked
def gather__2[A, B](a: Task[A], b: Task[B]) -> Task[tuple[A, B]]:
    return gathering([a.of, b.of], lambda: (a.result(), b.result()))


def gather__2_only[A, B](a: Task[A], b: Task[B]) -> Task[None]:
    return gathering([a.of, b.of], nothing)


@unpacked
def gather__3[A, B, C](a: Task[A], b: Task[B], c: Task[C]) -> Task[tuple[A, B, C]]:
    return gathering([a.of, b.of, c.of], lambda: (a.result(), b.result(), c.result()))


def gather__3_only[A, B, C](a: Task[A], b: Task[B], c: Task[C]) -> Task[None]:
    return gathering([a.of, b.of, c.of], nothing)


@unpacked
def gather__4[A, B, C, D](a: Task[A], b: Task[B], c: Task[C], d: Task[D]) -> Task[tuple[A, B, C, D]]:
    return gathering([a.of, b.of, c.of, d.of], lambda: (a.result(), b.result(), c.result(), d.result()))


def gather__4_only[A, B, C, D](a: Task[A], b: Task[B], c: Task[C], d: Task[D]) -> Task[None]:
    return gathering([a.of, b.of, c.of, d.of], nothing)


@unpacked
def gather__5[A, B, C, D, E](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E]) -> Task[tuple[A, B, C, D, E]]:
    return gathering([a.of, b.of, c.of, d.of, e.of], lambda: (a.result(), b.result(), c.result(), d.result(), e.result()))


def gather__5_only[A, B, C, D, E](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E]) -> Task[None]:
    return gathering([a.of, b.of, c.of, d.of, e.of], nothing)


@unpacked
def gather__6[A, B, C, D, E, F](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E], f: Task[F]) -> Task[tuple[A, B, C, D, E, F]]:
    return gathering([a.of, b.of, c.of, d.of, e.of, f.of], lambda: (a.result(), b.result(), c.result(), d.result(), e.result(), f.result()))


def gather__6_only[A, B, C, D, E, F](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E], f: Task[F]) -> Task[None]:
    return gathering([a.of, b.of, c.of, d.of, e.of, f.of], nothing)


def wait_for[T](fut: Task[T], timeout: int | float | None) -> Generator[None, None, T]:
    yield from package_awaited(called("wait_for", [fut.of, delay_of(timeout)]))
    return fut.read()


@handle
class Event:
    def __init__(self) -> None:
        self.of: PackageObject = called("Event", [])

    def is_set(self) -> bool:
        return told(self.of, "is_set")

    def set(self) -> None:
        asked(self.of, "set")

    def clear(self) -> None:
        asked(self.of, "clear")

    async def wait(self) -> bool:
        await asked(self.of, "wait")
        return True


@handle
class Lock:
    def __init__(self) -> None:
        self.of: PackageObject = called("Lock", [])

    def locked(self) -> bool:
        return told(self.of, "locked")

    async def acquire(self) -> bool:
        await asked(self.of, "acquire")
        return True

    def release(self) -> None:
        asked(self.of, "release")

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class Semaphore:
    def __init__(self, value: int = 1) -> None:
        self.of: PackageObject = called("Semaphore", [package_of_int(value)])

    def locked(self) -> bool:
        return told(self.of, "locked")

    async def acquire(self) -> bool:
        await asked(self.of, "acquire")
        return True

    def release(self) -> None:
        asked(self.of, "release")

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class BoundedSemaphore:
    def __init__(self, value: int = 1) -> None:
        self.of: PackageObject = called("BoundedSemaphore", [package_of_int(value)])

    def locked(self) -> bool:
        return told(self.of, "locked")

    async def acquire(self) -> bool:
        await asked(self.of, "acquire")
        return True

    def release(self) -> None:
        asked(self.of, "release")

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class Condition:
    def __init__(self, lock: Lock | None = None) -> None:
        self.lock: Lock = Lock() if lock is None else lock
        self.of: PackageObject = called("Condition", [self.lock.of])

    async def wait(self) -> bool:
        await asked(self.of, "wait")
        return True

    async def wait_for(self, predicate: Callable[[], bool]) -> bool:
        while not predicate():
            await self.wait()
        return True

    def notify(self, n: int = 1) -> None:
        package_call(package_read(self.of, "notify"), [package_of_int(n)], "")

    def notify_all(self) -> None:
        asked(self.of, "notify_all")

    async def __aenter__(self) -> None:
        await self.lock.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.lock.release()


class Items[T]:
    def __init__(self) -> None:
        self.front: list[T] = []
        self.back: list[T] = []


@handle
class Queue[T]:
    def __init__(self, maxsize: int = 0) -> None:
        items: Items[T] = Items()
        self.cell: Cell[Items[T]] = cell(items)
        self.of: PackageObject = called("Queue", [package_of_int(maxsize)])

    @property
    def maxsize(self) -> int:
        return int_of_package(package_read(self.of, "maxsize"), "int")

    def qsize(self) -> int:
        return int_of_package(asked(self.of, "qsize"), "int")

    def empty(self) -> bool:
        return told(self.of, "empty")

    def full(self) -> bool:
        return told(self.of, "full")

    async def put(self, item: own[T]) -> None:
        await package_call(package_read(self.of, "put"), [package_of_none()], "")
        raw_at(self.cell.spot, 0).back.append(item)

    def put_nowait(self, item: own[T]) -> None:
        package_call(package_read(self.of, "put_nowait"), [package_of_none()], "")
        raw_at(self.cell.spot, 0).back.append(item)

    async def get(self) -> T:
        await asked(self.of, "get")
        return self.taken()

    def get_nowait(self) -> T:
        asked(self.of, "get_nowait")
        return self.taken()

    @inner
    def taken(self) -> T:
        items = raw_at(self.cell.spot, 0)
        if not items.front:
            items.back.reverse()
            back, items.back = items.back, []
            items.front = back
        return items.front.pop()

    def task_done(self) -> None:
        asked(self.of, "task_done")

    async def join(self) -> None:
        await asked(self.of, "join")


@handle
class Timeout:
    def __init__(self, of: PackageObject) -> None:
        self.of: PackageObject = of

    def expired(self) -> bool:
        return told(self.of, "expired")

    async def __aenter__(self) -> Timeout:
        await self.of.__aenter__()
        return self

    async def __aexit__(self, kind: object, error: BaseException | None, trace: object) -> None:
        await package_exited(self.of, error)


def timeout(delay: int | float | None) -> Timeout:
    return Timeout(called("timeout", [delay_of(delay)]))


@handle
class TaskGroup:
    def __init__(self) -> None:
        self.of: PackageObject = called("TaskGroup", [])

    async def __aenter__(self) -> TaskGroup:
        await self.of.__aenter__()
        return self

    def create_task[T](self, coro: own[Generator[None, None, T]], *, name: str | None = None) -> Task[T]:
        answer: Cell[Answer[T]] = answer_of()
        made = coroutine(coro, answer)
        title = package_of_none() if name is None else package_of_str(name)
        return Task(package_call(package_read(self.of, "create_task"), [made, title], "name"), answer)

    async def __aexit__(self, kind: object, error: BaseException | None, trace: object) -> None:
        await package_exited(self.of, error)
