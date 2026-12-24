import re

from typethon.middle.natives import native_table
from typethon.middle.types import BOOL, EXCEPTION, FLOAT, INT, NONE, CoroT, Prim, Type

SYNC = "aio/sync.h"
GROUPS = "aio/groups.h"
SYNC_HANDLE = Prim("sync")
SYNC_NODE = Prim("syncnode")
PREFIX = "Asyncio"
WAITED_ON = tuple(f"{PREFIX}{name}" for name in ("Lock", "Event", "Condition", "Semaphore", "Queue"))
STREAMS = ("Port", "StreamReader", "StreamReaderProtocol", "StreamWriter", "Transport", "Server", "Socket")
HANDLES = (*WAITED_ON, *(f"{PREFIX}{name}" for name in ("Timeout", "TaskGroup", *STREAMS, "Loop", "Process")))
H, N, WAIT = SYNC_HANDLE, SYNC_NODE, CoroT("$future_sync", NONE, native="Asyncwait")
SIGNATURES: dict[str, tuple[tuple[Type, ...], Type]] = {
    "sync_new": ((INT, INT), H),
    "sync_get": ((H, INT), INT),
    "sync_set": ((H, INT, INT), NONE),
    "sync_count": ((H,), INT),
    "sync_waiter": ((H, INT), N),
    "sync_wait": ((N,), WAIT),
    "sync_state": ((N,), INT),
    "sync_cancel": ((N,), NONE),
    "sync_remove": ((N,), NONE),
    "sync_wake_first": ((H, INT), NONE),
    "sync_wake_next": ((H, INT), BOOL),
    "sync_wake_some": ((H, INT, INT), NONE),
    "sync_pop_wake": ((H, INT), NONE),
    "sync_waiting": ((H, INT), INT),
    "sync_live": ((H, INT), INT),
    "limit_start": ((H, FLOAT), NONE),
    "limit_forever": ((H,), NONE),
    "limit_end": ((H,), BOOL),
}
GROUPED: dict[str, tuple[tuple[Type, ...], Type]] = {
    "taskgroup_new": ((), H),
    "taskgroup_enter": ((H,), NONE),
    "taskgroup_exit": ((H,), NONE),
    "taskgroup_abort": ((H,), BOOL),
    "taskgroup_leave": ((H,), NONE),
    "taskgroup_count": ((H,), INT),
    "taskgroup_errors": ((H,), INT),
    "taskgroup_error": ((H,), EXCEPTION),
}
NATIVES = {**native_table(SIGNATURES, (SYNC,)), **native_table(GROUPED, (GROUPS,))}
PUSH, POP = "sync_push", "sync_pop"
NAMES = (
    "AsyncioT",
    "AsyncioQueueEmpty",
    "AsyncioQueueFull",
    "AsyncioLock",
    "AsyncioEvent",
    "AsyncioSemaphore",
    "AsyncioCondition",
    "AsyncioQueue",
    "AsyncioTimeout",
    "AsyncioTaskGroup",
)
IMPORTS = "from typing import Generic, TypeVar\nfrom typethon import own\n"
FOREVER = 9223372036854775807

SOURCE = f"""
AsyncioT = TypeVar("AsyncioT")


class AsyncioQueueEmpty(Exception):
    pass


class AsyncioQueueFull(Exception):
    pass


class AsyncioLock:
    def __init__(self) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(0, 0)

    def locked(self) -> bool:
        return ttw__native_sync_get(self.h, 0) != 0

    async def acquire(self) -> bool:
        if ttw__native_sync_get(self.h, 0) == 0 and ttw__native_sync_live(self.h, 0) == 0:
            ttw__native_sync_set(self.h, 0, 1)
            return True
        node = ttw__native_sync_waiter(self.h, 0)
        try:
            try:
                await ttw__native_sync_wait(node)
            finally:
                ttw__native_sync_remove(node)
        except CancelledError:
            if ttw__native_sync_get(self.h, 0) == 0:
                ttw__native_sync_wake_first(self.h, 0)
            raise
        ttw__native_sync_set(self.h, 0, 1)
        return True

    def release(self) -> None:
        if ttw__native_sync_get(self.h, 0) == 0:
            raise RuntimeError("Lock is not acquired.")
        ttw__native_sync_set(self.h, 0, 0)
        ttw__native_sync_wake_first(self.h, 0)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


class AsyncioEvent:
    def __init__(self) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(0, 0)

    def is_set(self) -> bool:
        return ttw__native_sync_get(self.h, 0) != 0

    def set(self) -> None:
        if ttw__native_sync_get(self.h, 0) == 0:
            ttw__native_sync_set(self.h, 0, 1)
            ttw__native_sync_wake_some(self.h, 0, {FOREVER})

    def clear(self) -> None:
        ttw__native_sync_set(self.h, 0, 0)

    async def wait(self) -> bool:
        if ttw__native_sync_get(self.h, 0) != 0:
            return True
        node = ttw__native_sync_waiter(self.h, 0)
        try:
            await ttw__native_sync_wait(node)
        finally:
            ttw__native_sync_remove(node)
        return True


class AsyncioSemaphore:
    def __init__(self, value: int = 1, bounded: bool = False) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self.h: ttw__sync_handle = ttw__native_sync_new(value, value)
        self.bounded: bool = bounded

    def locked(self) -> bool:
        return ttw__native_sync_get(self.h, 0) == 0 or ttw__native_sync_live(self.h, 0) > 0

    def wake_up_next(self) -> None:
        if ttw__native_sync_wake_next(self.h, 0):
            ttw__native_sync_set(self.h, 0, ttw__native_sync_get(self.h, 0) - 1)

    async def acquire(self) -> bool:
        if not self.locked():
            ttw__native_sync_set(self.h, 0, ttw__native_sync_get(self.h, 0) - 1)
            return True
        node = ttw__native_sync_waiter(self.h, 0)
        try:
            try:
                await ttw__native_sync_wait(node)
            finally:
                ttw__native_sync_remove(node)
        except CancelledError:
            if ttw__native_sync_state(node) != 2:
                ttw__native_sync_set(self.h, 0, ttw__native_sync_get(self.h, 0) + 1)
                self.wake_up_next()
            raise
        if ttw__native_sync_get(self.h, 0) > 0:
            self.wake_up_next()
        return True

    def release(self) -> None:
        if self.bounded and ttw__native_sync_get(self.h, 0) >= ttw__native_sync_get(self.h, 1):
            raise ValueError("BoundedSemaphore released too many times")
        ttw__native_sync_set(self.h, 0, ttw__native_sync_get(self.h, 0) + 1)
        self.wake_up_next()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


class AsyncioCondition:
    def __init__(self, lock: AsyncioLock | None = None) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(0, 0)
        if lock is None:
            self.lock: AsyncioLock = AsyncioLock()
        else:
            self.lock = lock

    def locked(self) -> bool:
        return self.lock.locked()

    async def acquire(self) -> bool:
        return await self.lock.acquire()

    def release(self) -> None:
        self.lock.release()

    async def wait(self) -> bool:
        if not self.lock.locked():
            raise RuntimeError("cannot wait on un-acquired lock")
        self.lock.release()
        node = ttw__native_sync_waiter(self.h, 0)
        cancelled = False
        try:
            try:
                await ttw__native_sync_wait(node)
            finally:
                ttw__native_sync_remove(node)
        except CancelledError:
            cancelled = True
        while True:
            try:
                await self.lock.acquire()
                break
            except CancelledError:
                cancelled = True
        if cancelled:
            raise CancelledError()
        return True

    def notify(self, n: int = 1) -> None:
        if not self.lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        ttw__native_sync_wake_some(self.h, 0, n)

    def notify_all(self) -> None:
        self.notify(ttw__native_sync_waiting(self.h, 0))

    async def __aenter__(self) -> None:
        await self.lock.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.lock.release()


class AsyncioQueue(Generic[AsyncioT]):
    def __init__(self, maxsize: int = 0) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(maxsize, 0)
        self.finished: AsyncioEvent = AsyncioEvent()
        self.finished.set()
        self.witness: list[AsyncioT] = []

    def qsize(self) -> int:
        return ttw__native_sync_count(self.h)

    @property
    def maxsize(self) -> int:
        return ttw__native_sync_get(self.h, 0)

    def empty(self) -> bool:
        return ttw__native_sync_count(self.h) == 0

    def full(self) -> bool:
        if ttw__native_sync_get(self.h, 0) <= 0:
            return False
        return ttw__native_sync_count(self.h) >= ttw__native_sync_get(self.h, 0)

    async def put(self, item: own[AsyncioT]) -> None:
        while self.full():
            putter = ttw__native_sync_waiter(self.h, 1)
            try:
                await ttw__native_sync_wait(putter)
            except CancelledError:
                ttw__native_sync_cancel(putter)
                ttw__native_sync_remove(putter)
                if not self.full() and ttw__native_sync_state(putter) != 2:
                    ttw__native_sync_pop_wake(self.h, 1)
                raise
        self.put_nowait(item)

    def put_nowait(self, item: own[AsyncioT]) -> None:
        if self.full():
            raise AsyncioQueueFull()
        ttw__native_sync_push(self.h, item)
        ttw__native_sync_set(self.h, 1, ttw__native_sync_get(self.h, 1) + 1)
        self.finished.clear()
        ttw__native_sync_pop_wake(self.h, 0)

    async def get(self) -> AsyncioT:
        while self.empty():
            getter = ttw__native_sync_waiter(self.h, 0)
            try:
                await ttw__native_sync_wait(getter)
            except CancelledError:
                ttw__native_sync_cancel(getter)
                ttw__native_sync_remove(getter)
                if not self.empty() and ttw__native_sync_state(getter) != 2:
                    ttw__native_sync_pop_wake(self.h, 0)
                raise
        return self.get_nowait()

    def get_nowait(self) -> AsyncioT:
        if self.empty():
            raise AsyncioQueueEmpty()
        item = ttw__native_sync_pop(self.h, self.witness)
        ttw__native_sync_pop_wake(self.h, 1)
        return item

    def task_done(self) -> None:
        if ttw__native_sync_get(self.h, 1) <= 0:
            raise ValueError("task_done() called too many times")
        ttw__native_sync_set(self.h, 1, ttw__native_sync_get(self.h, 1) - 1)
        if ttw__native_sync_get(self.h, 1) == 0:
            self.finished.set()

    async def join(self) -> None:
        if ttw__native_sync_get(self.h, 1) > 0:
            await self.finished.wait()


class AsyncioTimeout:
    def __init__(self, delay: float, forever: bool = False) -> None:
        self.h: ttw__sync_handle = ttw__native_sync_new(0, 0)
        self.delay: float = delay
        self.forever: bool = forever

    async def __aenter__(self) -> None:
        if self.forever:
            ttw__native_limit_forever(self.h)
        else:
            ttw__native_limit_start(self.h, self.delay)

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        ttw__native_limit_end(self.h)

    async def __aexit_cancelled__(self) -> None:
        if ttw__native_limit_end(self.h):
            raise TimeoutError()


class AsyncioTaskGroup:
    def __init__(self) -> None:
        self.h: ttw__sync_handle = ttw__native_taskgroup_new()

    def create_task(self) -> None:
        pass

    async def settle(self) -> bool:
        ttw__native_taskgroup_exit(self.h)
        cancelled = False
        while ttw__native_taskgroup_count(self.h) > 0:
            node = ttw__native_sync_waiter(self.h, 0)
            try:
                try:
                    await ttw__native_sync_wait(node)
                finally:
                    ttw__native_sync_remove(node)
            except CancelledError:
                if ttw__native_taskgroup_abort(self.h):
                    cancelled = True
        ttw__native_taskgroup_leave(self.h)
        return cancelled

    def fail(self, last: Exception | None = None) -> None:
        found: list[Exception] = []
        while ttw__native_taskgroup_errors(self.h) > 0:
            found.append(ttw__native_taskgroup_error(self.h))
        if last is not None:
            found.append(last)
        if len(found) > 0:
            raise ExceptionGroup("unhandled errors in a TaskGroup", found) from None

    async def __aenter__(self) -> "AsyncioTaskGroup":
        ttw__native_taskgroup_enter(self.h)
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        if kind is not None:
            ttw__native_taskgroup_abort(self.h)
        cancelled = await self.settle()
        if kind is not None:
            return
        self.fail()
        if cancelled:
            raise CancelledError()

    async def __aexit_cancelled__(self) -> None:
        ttw__native_taskgroup_abort(self.h)
        await self.settle()
        self.fail()

    async def __aexit_raised__(self, error: Exception) -> None:
        ttw__native_taskgroup_abort(self.h)
        await self.settle()
        self.fail(error)
"""

NEEDS = {
    "AsyncioCondition": ("AsyncioLock",),
    "AsyncioQueue": ("AsyncioT", "AsyncioEvent", "AsyncioQueueEmpty", "AsyncioQueueFull"),
}


def parts() -> dict[str, str]:
    chunks = [c.strip("\n") for c in SOURCE.split("\n\n\n") if c.strip()]
    names = [re.match(r"class (\w+)|(\w+) =", c) for c in chunks]
    return {m.group(1) or m.group(2): c for m, c in zip(names, chunks, strict=True) if m is not None}


def prelude(used: set[str]) -> str:
    needed = {*used, *(n for u in used for n in NEEDS.get(u, ()))}
    return "\n\n\n".join(text for name, text in parts().items() if name in needed) + "\n"
