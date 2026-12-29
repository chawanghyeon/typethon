import re

from typethon.middle.limits import AS_INT
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, EXCEPTION, FLOAT, INT, NONE, CoroT, Prim

SYNC = "aio/sync.h"
GROUPS = "aio/groups.h"
SYNC_HANDLE = Prim("sync")
SYNC_NODE = Prim("syncnode")
PREFIX = "Asyncio"
WAITED_ON = tuple(f"{PREFIX}{name}" for name in ("Lock", "Event", "Condition", "Semaphore", "Queue"))
STREAMS = ("Port", "StreamReader", "StreamReaderProtocol", "StreamWriter", "Transport", "Server", "Socket")
HANDLES = (*WAITED_ON, *(f"{PREFIX}{name}" for name in ("Timeout", "TaskGroup", *STREAMS, "Loop", "Process")))
H, N, WAIT = SYNC_HANDLE, SYNC_NODE, CoroT("$future_sync", NONE, native="Asyncwait")
SIGNATURES: Signatures = {
    "sync_new": ((INT, INT), H),
    "sync_get": ((H, INT), INT),
    "sync_set": ((H, INT, INT), NONE),
    "sync_count": ((H,), INT),
    "sync_waiter": ((H, AS_INT), N),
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
    "limit_expired": ((H,), BOOL),
}
GROUPED: Signatures = {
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
    "AsyncioBoundedSemaphore",
    "AsyncioBounded",
    "AsyncioCondition",
    "AsyncioQueue",
    "AsyncioTimeout",
    "AsyncioTaskGroup",
)
IMPORTS = "from collections.abc import Callable\nfrom typing import Generic, TypeVar\nfrom typethon import own\n"
FOREVER = 9223372036854775807

SOURCE = f"""
AsyncioT = TypeVar("AsyncioT")


class AsyncioQueueEmpty(Exception):
    pass


class AsyncioQueueFull(Exception):
    pass


class AsyncioLock:
    def __init__(self) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(0, 0)

    def locked(self) -> bool:
        return ttw__native_sync_get(self.ttw__h, 0) != 0

    async def acquire(self) -> bool:
        if ttw__native_sync_get(self.ttw__h, 0) == 0 and ttw__native_sync_live(self.ttw__h, 0) == 0:
            ttw__native_sync_set(self.ttw__h, 0, 1)
            return True
        node = ttw__native_sync_waiter(self.ttw__h, 0)
        try:
            try:
                await ttw__native_sync_wait(node)
            finally:
                ttw__native_sync_remove(node)
        except CancelledError:
            if ttw__native_sync_get(self.ttw__h, 0) == 0:
                ttw__native_sync_wake_first(self.ttw__h, 0)
            raise
        ttw__native_sync_set(self.ttw__h, 0, 1)
        return True

    def release(self) -> None:
        if ttw__native_sync_get(self.ttw__h, 0) == 0:
            raise RuntimeError("Lock is not acquired.")
        ttw__native_sync_set(self.ttw__h, 0, 0)
        ttw__native_sync_wake_first(self.ttw__h, 0)

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


class AsyncioEvent:
    def __init__(self) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(0, 0)

    def is_set(self) -> bool:
        return ttw__native_sync_get(self.ttw__h, 0) != 0

    def set(self) -> None:
        if ttw__native_sync_get(self.ttw__h, 0) == 0:
            ttw__native_sync_set(self.ttw__h, 0, 1)
            ttw__native_sync_wake_some(self.ttw__h, 0, {FOREVER})

    def clear(self) -> None:
        ttw__native_sync_set(self.ttw__h, 0, 0)

    async def wait(self) -> bool:
        if ttw__native_sync_get(self.ttw__h, 0) != 0:
            return True
        node = ttw__native_sync_waiter(self.ttw__h, 0)
        try:
            await ttw__native_sync_wait(node)
        finally:
            ttw__native_sync_remove(node)
        return True


class AsyncioSemaphore:
    def __init__(self, value: int = 1, *, ttw__bounded: bool = False) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(value, value)
        self.ttw__bounded: bool = ttw__bounded

    def locked(self) -> bool:
        return ttw__native_sync_get(self.ttw__h, 0) == 0 or ttw__native_sync_live(self.ttw__h, 0) > 0

    def ttw__wake_up_next(self) -> None:
        if ttw__native_sync_wake_next(self.ttw__h, 0):
            ttw__native_sync_set(self.ttw__h, 0, ttw__native_sync_get(self.ttw__h, 0) - 1)

    async def acquire(self) -> bool:
        if not self.locked():
            ttw__native_sync_set(self.ttw__h, 0, ttw__native_sync_get(self.ttw__h, 0) - 1)
            return True
        node = ttw__native_sync_waiter(self.ttw__h, 0)
        try:
            try:
                await ttw__native_sync_wait(node)
            finally:
                ttw__native_sync_remove(node)
        except CancelledError:
            if ttw__native_sync_state(node) != 2:
                ttw__native_sync_set(self.ttw__h, 0, ttw__native_sync_get(self.ttw__h, 0) + 1)
                self.ttw__wake_up_next()
            raise
        if ttw__native_sync_get(self.ttw__h, 0) > 0:
            self.ttw__wake_up_next()
        return True

    def release(self) -> None:
        if self.ttw__bounded and ttw__native_sync_get(self.ttw__h, 0) >= ttw__native_sync_get(self.ttw__h, 1):
            raise ValueError("BoundedSemaphore released too many times")
        ttw__native_sync_set(self.ttw__h, 0, ttw__native_sync_get(self.ttw__h, 0) + 1)
        self.ttw__wake_up_next()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.release()


class AsyncioBoundedSemaphore(AsyncioSemaphore):
    def __init__(self, value: int = 1) -> None:
        super().__init__(value, ttw__bounded=True)


def AsyncioBounded(value: int = 1) -> AsyncioSemaphore:
    return AsyncioSemaphore(value, ttw__bounded=True)


class AsyncioCondition:
    def __init__(self, lock: AsyncioLock | None = None) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(0, 0)
        if lock is None:
            self.ttw__lock: AsyncioLock = AsyncioLock()
        else:
            self.ttw__lock = lock

    def locked(self) -> bool:
        return self.ttw__lock.locked()

    async def acquire(self) -> bool:
        return await self.ttw__lock.acquire()

    def release(self) -> None:
        self.ttw__lock.release()

    async def wait(self) -> bool:
        if not self.ttw__lock.locked():
            raise RuntimeError("cannot wait on un-acquired lock")
        self.ttw__lock.release()
        node = ttw__native_sync_waiter(self.ttw__h, 0)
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
                await self.ttw__lock.acquire()
                break
            except CancelledError:
                cancelled = True
        if cancelled:
            raise CancelledError()
        return True

    async def wait_for(self, predicate: Callable[[], bool]) -> bool:
        while not predicate():
            await self.wait()
        return True

    def notify(self, n: int = 1) -> None:
        if not self.ttw__lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        ttw__native_sync_wake_some(self.ttw__h, 0, n)

    def notify_all(self) -> None:
        self.notify(ttw__native_sync_waiting(self.ttw__h, 0))

    async def __aenter__(self) -> None:
        await self.ttw__lock.acquire()

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        self.ttw__lock.release()


class AsyncioQueue(Generic[AsyncioT]):
    def __init__(self, maxsize: int = 0) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(maxsize, 0)
        self.ttw__finished: AsyncioEvent = AsyncioEvent()
        self.ttw__finished.set()
        self.ttw__witness: list[AsyncioT] = []

    def qsize(self) -> int:
        return ttw__native_sync_count(self.ttw__h)

    @property
    def maxsize(self) -> int:
        return ttw__native_sync_get(self.ttw__h, 0)

    def empty(self) -> bool:
        return ttw__native_sync_count(self.ttw__h) == 0

    def full(self) -> bool:
        if ttw__native_sync_get(self.ttw__h, 0) <= 0:
            return False
        return ttw__native_sync_count(self.ttw__h) >= ttw__native_sync_get(self.ttw__h, 0)

    async def put(self, item: own[AsyncioT]) -> None:
        while self.full():
            putter = ttw__native_sync_waiter(self.ttw__h, 1)
            try:
                await ttw__native_sync_wait(putter)
            except CancelledError:
                ttw__native_sync_cancel(putter)
                ttw__native_sync_remove(putter)
                if not self.full() and ttw__native_sync_state(putter) != 2:
                    ttw__native_sync_pop_wake(self.ttw__h, 1)
                raise
        self.put_nowait(item)

    def put_nowait(self, item: own[AsyncioT]) -> None:
        if self.full():
            raise AsyncioQueueFull()
        ttw__native_sync_push(self.ttw__h, item)
        ttw__native_sync_set(self.ttw__h, 1, ttw__native_sync_get(self.ttw__h, 1) + 1)
        self.ttw__finished.clear()
        ttw__native_sync_pop_wake(self.ttw__h, 0)

    async def get(self) -> AsyncioT:
        while self.empty():
            getter = ttw__native_sync_waiter(self.ttw__h, 0)
            try:
                await ttw__native_sync_wait(getter)
            except CancelledError:
                ttw__native_sync_cancel(getter)
                ttw__native_sync_remove(getter)
                if not self.empty() and ttw__native_sync_state(getter) != 2:
                    ttw__native_sync_pop_wake(self.ttw__h, 0)
                raise
        return self.get_nowait()

    def get_nowait(self) -> AsyncioT:
        if self.empty():
            raise AsyncioQueueEmpty()
        item = ttw__native_sync_pop(self.ttw__h, self.ttw__witness)
        ttw__native_sync_pop_wake(self.ttw__h, 1)
        return item

    def task_done(self) -> None:
        if ttw__native_sync_get(self.ttw__h, 1) <= 0:
            raise ValueError("task_done() called too many times")
        ttw__native_sync_set(self.ttw__h, 1, ttw__native_sync_get(self.ttw__h, 1) - 1)
        if ttw__native_sync_get(self.ttw__h, 1) == 0:
            self.ttw__finished.set()

    async def join(self) -> None:
        if ttw__native_sync_get(self.ttw__h, 1) > 0:
            await self.ttw__finished.wait()


class AsyncioTimeout:
    def __init__(self, delay: int | float | None) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_sync_new(0, 0)
        self.ttw__delay: float | None = None if delay is None else float(delay)

    def expired(self) -> bool:
        return ttw__native_limit_expired(self.ttw__h)

    async def __aenter__(self) -> "AsyncioTimeout":
        delay = self.ttw__delay
        if delay is None:
            ttw__native_limit_forever(self.ttw__h)
        else:
            ttw__native_limit_start(self.ttw__h, delay)
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        ttw__native_limit_end(self.ttw__h)

    async def __aexit_cancelled__(self) -> None:
        if ttw__native_limit_end(self.ttw__h):
            raise TimeoutError()


class AsyncioTaskGroup:
    def __init__(self) -> None:
        self.ttw__h: ttw__sync_handle = ttw__native_taskgroup_new()

    def create_task(self) -> None:
        pass

    async def ttw__settle(self) -> bool:
        ttw__native_taskgroup_exit(self.ttw__h)
        cancelled = False
        while ttw__native_taskgroup_count(self.ttw__h) > 0:
            node = ttw__native_sync_waiter(self.ttw__h, 0)
            try:
                try:
                    await ttw__native_sync_wait(node)
                finally:
                    ttw__native_sync_remove(node)
            except CancelledError:
                if ttw__native_taskgroup_abort(self.ttw__h):
                    cancelled = True
        ttw__native_taskgroup_leave(self.ttw__h)
        return cancelled

    def ttw__fail(self, last: BaseException | None = None) -> None:
        found: list[BaseException] = []
        while ttw__native_taskgroup_errors(self.ttw__h) > 0:
            found.append(ttw__native_taskgroup_error(self.ttw__h))
        if last is not None:
            found.append(last)
        if len(found) > 0:
            raise BaseExceptionGroup("unhandled errors in a TaskGroup", found) from None

    async def __aenter__(self) -> "AsyncioTaskGroup":
        ttw__native_taskgroup_enter(self.ttw__h)
        return self

    async def __aexit__(self, kind: object, error: object, trace: object) -> None:
        if kind is not None:
            ttw__native_taskgroup_abort(self.ttw__h)
        cancelled = await self.ttw__settle()
        if kind is not None:
            return
        self.ttw__fail()
        if cancelled:
            raise CancelledError()

    async def __aexit_cancelled__(self) -> None:
        ttw__native_taskgroup_abort(self.ttw__h)
        await self.ttw__settle()
        self.ttw__fail()

    async def __aexit_raised__(self, error: BaseException) -> None:
        ttw__native_taskgroup_abort(self.ttw__h)
        await self.ttw__settle()
        if isinstance(error, (SystemExit, KeyboardInterrupt)):
            return
        self.ttw__fail(error)
"""

NEEDS = {
    "AsyncioBoundedSemaphore": ("AsyncioSemaphore",),
    "AsyncioBounded": ("AsyncioSemaphore",),
    "AsyncioCondition": ("AsyncioLock",),
    "AsyncioQueue": ("AsyncioT", "AsyncioEvent", "AsyncioQueueEmpty", "AsyncioQueueFull"),
}


def parts() -> dict[str, str]:
    chunks = [c.strip("\n") for c in SOURCE.split("\n\n\n") if c.strip()]
    names = [re.match(r"(?:class|def) (\w+)|(\w+) =", c) for c in chunks]
    return {m.group(1) or m.group(2): c for m, c in zip(names, chunks, strict=True) if m is not None}


def prelude(used: set[str]) -> str:
    needed = {*used, *(n for u in used for n in NEEDS.get(u, ()))}
    return "\n\n\n".join(text for name, text in parts().items() if name in needed) + "\n"
