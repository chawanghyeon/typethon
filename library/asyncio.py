import asyncio.subprocess as subprocess
from collections.abc import Callable, Generator
from typing import Self

from _hearing import AbstractEventLoop, Handle, TimerHandle, get_event_loop, get_running_loop
from _loop import (
    CANCELLED,
    CancelledError,
    DONE,
    FUTURE,
    GROUP,
    InvalidStateError,
    LIMIT,
    Link,
    QueueEmpty,
    QueueFull,
    Task,
    WAITING,
    aborted,
    cancel,
    create_task,
    crowd,
    dropped,
    gather,
    later,
    listen,
    made,
    running,
    run,
    seconds,
    settle,
    sleep,
    soon,
    state_of,
    wait_for,
    waited,
)
from _offspring import create_subprocess_exec, create_subprocess_shell
from _streams import (
    IncompleteReadError,
    LimitOverrunError,
    Server,
    StreamReader,
    StreamReaderProtocol,
    StreamWriter,
    Transport,
    open_connection,
    open_unix_connection,
    start_server,
    start_unix_server,
)
from typethon import inout, own

__all__ = [
    "StreamReaderProtocol",
    "subprocess",
    "create_subprocess_shell",
    "create_subprocess_exec",
    "get_running_loop",
    "get_event_loop",
    "TimerHandle",
    "Handle",
    "AbstractEventLoop",
    "start_unix_server",
    "start_server",
    "open_unix_connection",
    "open_connection",
    "Transport",
    "StreamWriter",
    "StreamReader",
    "Server",
    "LimitOverrunError",
    "IncompleteReadError",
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
    "Future": "use an `asyncio.Queue` of one item, or an `asyncio.Event` beside the value",
    "Runner": "call `asyncio.run(main())`",
    "all_tasks": "keep the tasks that `asyncio.create_task` gives in a list",
    "as_completed": "have each task put its result into an `asyncio.Queue`, and read the queue",
    "current_task": "keep the task that `asyncio.create_task` gives in a variable",
    "ensure_future": "call `asyncio.create_task`",
    "new_event_loop": "call `asyncio.run(main())`",
    "set_event_loop": "call `asyncio.run(main())`",
    "shield": "have the task set an `asyncio.Event` at its end, and wait for the event, whose wait may be cancelled alone",
    "to_thread": "one thread runs the program; call the function, or run it as a program of its own with `asyncio.create_subprocess_exec`",
    "wait": "wait for every task with `asyncio.gather`, inside `asyncio.timeout` where the wait has a limit",
}


class Flag:
    def __init__(self, count: int) -> None:
        self.count: int = count
        self.waiters: list[Link] = []


def has_live(waiters: list[Link]) -> bool:
    return any(state_of(link) != CANCELLED for link in waiters)


@handle
class Event:
    def __init__(self) -> None:
        self.cell: Cell[Flag] = cell(Flag(0))

    def is_set(self) -> bool:
        return raw_at(self.cell.spot, 0).count == 1

    def set(self) -> None:
        flag = raw_at(self.cell.spot, 0)
        if flag.count == 0:
            flag.count = 1
            for link in flag.waiters:
                settle(link, DONE)

    def clear(self) -> None:
        raw_at(self.cell.spot, 0).count = 0

    async def wait(self) -> bool:
        if self.is_set():
            return True
        link = made(FUTURE)
        raw_at(self.cell.spot, 0).waiters.append(link)
        try:
            await waited(link)
        finally:
            dropped(raw_at(self.cell.spot, 0).waiters, link)
        return True


@handle
class Lock:
    def __init__(self) -> None:
        self.cell: Cell[Flag] = cell(Flag(0))

    def locked(self) -> bool:
        return raw_at(self.cell.spot, 0).count == 1

    async def acquire(self) -> bool:
        flag = raw_at(self.cell.spot, 0)
        if flag.count == 0 and not has_live(flag.waiters):
            flag.count = 1
            return True
        link = made(FUTURE)
        flag.waiters.append(link)
        try:
            try:
                await waited(link)
            finally:
                dropped(raw_at(self.cell.spot, 0).waiters, link)
        except CancelledError:
            if not self.locked():
                self.wake()
            raise
        raw_at(self.cell.spot, 0).count = 1
        return True

    def release(self) -> None:
        flag = raw_at(self.cell.spot, 0)
        if flag.count == 0:
            raise RuntimeError("Lock is not acquired.")
        flag.count = 0
        self.wake()

    @inner
    def wake(self) -> None:
        flag = raw_at(self.cell.spot, 0)
        if flag.waiters:
            settle(flag.waiters[0], DONE)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class Semaphore:
    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self.cell: Cell[Flag] = cell(Flag(value))

    def locked(self) -> bool:
        flag = raw_at(self.cell.spot, 0)
        return flag.count == 0 or has_live(flag.waiters)

    async def acquire(self) -> bool:
        if not self.locked():
            raw_at(self.cell.spot, 0).count -= 1
            return True
        link = made(FUTURE)
        raw_at(self.cell.spot, 0).waiters.append(link)
        try:
            try:
                await waited(link)
            finally:
                dropped(raw_at(self.cell.spot, 0).waiters, link)
        except CancelledError:
            if state_of(link) != CANCELLED:
                self.release()
            raise
        if raw_at(self.cell.spot, 0).count > 0:
            self.wake()
        return True

    def release(self) -> None:
        raw_at(self.cell.spot, 0).count += 1
        self.wake()

    @inner
    def wake(self) -> None:
        flag = raw_at(self.cell.spot, 0)
        for link in flag.waiters:
            if state_of(link) == WAITING:
                flag.count -= 1
                settle(link, DONE)
                return

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class BoundedSemaphore:
    def __init__(self, value: int = 1) -> None:
        self.inner: Semaphore = Semaphore(value)
        self.most: int = value

    def locked(self) -> bool:
        return self.inner.locked()

    async def acquire(self) -> bool:
        return await self.inner.acquire()

    def release(self) -> None:
        if raw_at(self.inner.cell.spot, 0).count >= self.most:
            raise ValueError("BoundedSemaphore released too many times")
        self.inner.release()

    async def __aenter__(self) -> None:
        await self.inner.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


@handle
class Condition:
    def __init__(self, lock: Lock | None = None) -> None:
        self.lock: Lock = Lock() if lock is None else lock
        self.cell: Cell[Flag] = cell(Flag(0))

    @inner
    def locked(self) -> bool:
        return self.lock.locked()

    @inner
    async def acquire(self) -> bool:
        return await self.lock.acquire()

    @inner
    def release(self) -> None:
        self.lock.release()

    async def wait(self) -> bool:
        if not self.lock.locked():
            raise RuntimeError("cannot wait on un-acquired lock")
        self.lock.release()
        try:
            link = made(FUTURE)
            raw_at(self.cell.spot, 0).waiters.append(link)
            try:
                await waited(link)
            finally:
                dropped(raw_at(self.cell.spot, 0).waiters, link)
        finally:
            is_cancelled = False
            while True:
                try:
                    await self.lock.acquire()
                    break
                except CancelledError:
                    is_cancelled = True
            if is_cancelled:
                raise CancelledError()
        return True

    async def wait_for(self, predicate: Callable[[], bool]) -> bool:
        while not predicate():
            await self.wait()
        return True

    def notify(self, n: int = 1) -> None:
        if not self.lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        left = n
        for link in raw_at(self.cell.spot, 0).waiters:
            if left > 0 and state_of(link) == WAITING:
                left -= 1
                settle(link, DONE)

    def notify_all(self) -> None:
        self.notify(len(raw_at(self.cell.spot, 0).waiters))

    async def __aenter__(self) -> None:
        await self.lock.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.lock.release()


class Items[T]:
    def __init__(self, most: int) -> None:
        self.most: int = most
        self.front: list[T] = []
        self.back: list[T] = []
        self.getters: list[Link] = []
        self.putters: list[Link] = []
        self.unfinished: int = 0


def wake_next(waiters: inout[list[Link]]) -> None:
    while waiters:
        link = waiters.pop(0)
        if state_of(link) == WAITING:
            return settle(link, DONE)


@handle
class Queue[T]:
    def __init__(self, maxsize: int = 0) -> None:
        items: Items[T] = Items(maxsize)
        self.cell: Cell[Items[T]] = cell(items)
        self.is_finished: Event = Event()
        self.is_finished.set()

    @property
    def maxsize(self) -> int:
        return raw_at(self.cell.spot, 0).most

    def qsize(self) -> int:
        items = raw_at(self.cell.spot, 0)
        return len(items.front) + len(items.back)

    def empty(self) -> bool:
        return self.qsize() == 0

    def full(self) -> bool:
        most = raw_at(self.cell.spot, 0).most
        return most > 0 and self.qsize() >= most

    async def put(self, item: own[T]) -> None:
        while self.full():
            link = made(FUTURE)
            raw_at(self.cell.spot, 0).putters.append(link)
            try:
                await waited(link)
            except BaseException:
                cancel(link)
                dropped(raw_at(self.cell.spot, 0).putters, link)
                if not self.full() and state_of(link) != CANCELLED:
                    wake_next(raw_at(self.cell.spot, 0).putters)
                raise
        self.put_nowait(item)

    def put_nowait(self, item: own[T]) -> None:
        if self.full():
            raise QueueFull()
        items = raw_at(self.cell.spot, 0)
        items.back.append(item)
        items.unfinished += 1
        self.is_finished.clear()
        wake_next(items.getters)

    async def get(self) -> T:
        while self.empty():
            link = made(FUTURE)
            raw_at(self.cell.spot, 0).getters.append(link)
            try:
                await waited(link)
            except BaseException:
                cancel(link)
                dropped(raw_at(self.cell.spot, 0).getters, link)
                if not self.empty() and state_of(link) != CANCELLED:
                    wake_next(raw_at(self.cell.spot, 0).getters)
                raise
        return self.get_nowait()

    def get_nowait(self) -> T:
        items = raw_at(self.cell.spot, 0)
        if not items.front:
            if not items.back:
                raise QueueEmpty()
            items.back.reverse()
            back, items.back = items.back, []
            items.front = back
        item = items.front.pop()
        wake_next(items.putters)
        return item

    def task_done(self) -> None:
        items = raw_at(self.cell.spot, 0)
        if items.unfinished <= 0:
            raise ValueError("task_done() called too many times")
        items.unfinished -= 1
        if items.unfinished == 0:
            self.is_finished.set()

    async def join(self) -> None:
        if raw_at(self.cell.spot, 0).unfinished > 0:
            await self.is_finished.wait()


@handle
class Timeout:
    def __init__(self, delay: float | None) -> None:
        self.link: Link = made(LIMIT)
        self.delay: float | None = delay

    def expired(self) -> bool:
        return state_of(self.link) == DONE

    async def __aenter__(self) -> Timeout:
        core = raw_at(self.link.core, 0)
        task = running()
        if core.is_started:
            raise RuntimeError("Timeout has already been entered")
        if task is None:
            raise RuntimeError("Timeout should be used inside a task")
        core.is_started = True
        core.waits_on = task
        core.requests = raw_at(task.core, 0).requests
        delay = self.delay
        if delay is not None:
            if delay <= 0.0:
                soon(self.link)
            else:
                later(delay, self.link)
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        core = raw_at(self.link.core, 0)
        task = core.waits_on
        core.waits_on = None
        if core.state != DONE:
            return settle(self.link, CANCELLED)
        if task is not None:
            running = raw_at(task.core, 0)
            if running.requests > 0:
                running.requests -= 1
            if running.requests <= core.requests and isinstance(error, CancelledError):
                raise TimeoutError()


def timeout(delay: int | float | None) -> Timeout:
    return Timeout(None if delay is None else seconds(delay))


@handle
class TaskGroup:
    def __init__(self) -> None:
        self.link: Link = made(GROUP)

    @inner
    def told(self, what: str) -> RuntimeError:
        core = raw_at(self.link.core, 0)
        tasks = f" tasks={len(crowd(self.link).parts)}" if crowd(self.link).parts else ""
        errors = f" errors={len(crowd(self.link).errors)}" if crowd(self.link).errors else ""
        state = " cancelling" if core.throws else " entered" if core.is_started else ""
        return RuntimeError(f"TaskGroup <TaskGroup{tasks}{errors}{state}> {what}")

    async def __aenter__(self) -> TaskGroup:
        core = raw_at(self.link.core, 0)
        if core.is_started:
            raise self.told("has already been entered")
        core.is_started = True
        core.waits_on = running()
        return self

    def create_task[T](self, coro: own[Generator[None, None, T]], *, name: str | None = None) -> Task[T]:
        core = raw_at(self.link.core, 0)
        if not core.is_started:
            raise self.told("has not been entered")
        if core.left == 1 and not crowd(self.link).parts:
            raise self.told("is finished")
        if core.throws:
            raise self.told("is shutting down")
        task = create_task(coro)
        listen(task.link, self.link)
        crowd(self.link).parts.append(task.link)
        return task

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        core = raw_at(self.link.core, 0)
        core.left = 1
        is_cancelled = isinstance(error, CancelledError)
        parent = core.waits_on
        if core.is_asked and parent is not None:
            running = raw_at(parent.core, 0)
            if running.requests > 0:
                running.requests -= 1
            if running.requests == 0:
                is_cancelled = False
        if error is not None and not core.throws:
            aborted(self.link)
        while crowd(self.link).parts:
            until = made(FUTURE)
            crowd(self.link).until = until
            try:
                await waited(until)
            except CancelledError:
                if not raw_at(self.link.core, 0).throws:
                    is_cancelled = True
                    aborted(self.link)
        last = raw_at(self.link.core, 0)
        crowd(self.link).until = None
        last.waits_on = None
        if is_cancelled and not crowd(self.link).errors:
            raise error if error is not None and isinstance(error, CancelledError) else CancelledError()
        if error is not None and not isinstance(error, CancelledError):
            crowd(self.link).errors.append(raw_copy(error))
        if crowd(self.link).errors:
            errors = exchanged(crowd(self.link).errors, [])
            raise ExceptionGroup("unhandled errors in a TaskGroup", only_errors(errors))
