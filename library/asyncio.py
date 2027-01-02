from collections.abc import Callable, Generator
from typing import Self

from _contexts import State, copied_context, running_context, switched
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

WAITING = 0
DONE = 1
FAILED = 2
CANCELLED = 3

FUTURE = 0
TASK = 1
GATHER = 2
LIMIT = 3
GROUP = 4

def monotonic() -> float: ...


def pause(seconds: float) -> None: ...


def interrupt_taken() -> bool: ...


def interrupt_held(is_held: bool) -> None: ...


class CancelledError(BaseException):
    pass


class InvalidStateError(Exception):
    pass


class QueueEmpty(Exception):
    pass


class QueueFull(Exception):
    pass


class Job:
    def step(self: inout[Self]) -> bool:
        return True


@handle
class Link:
    def __init__(self, core: Raw[Core]) -> None:
        self.core: Raw[Core] = core

    def __share__(self) -> Link:
        core = raw_at(self.core, 0)
        core.holders = raw_wrap_add(core.holders, 1)
        return Link(self.core)

    def __del__(self: inout[Self]) -> None:
        core = raw_at(self.core, 0)
        core.holders = raw_wrap_add(core.holders, -1)
        if core.holders == 0:
            unlinked(self.core)


def unlinked(core: Raw[Core]) -> None:
    raw_drop(core, 0)
    raw_free(core)


class Crowd:
    def __init__(self) -> None:
        self.told: list[Link] = []
        self.parts: list[Link] = []
        self.errors: list[BaseException] = []
        self.until: Link | None = None


class Core:
    def __init__(self, kind: int, number: int) -> None:
        self.holders: int = 1
        self.kind: int = kind
        self.number: int = number
        self.state: int = WAITING
        self.left: int = 0
        self.requests: int = 0
        self.place: int = 0
        self.is_full: bool = False
        self.is_started: bool = False
        self.is_asked: bool = False
        self.throws: bool = False
        self.error: BaseException | None = None
        self.job: Job | None = None
        self.waits_on: Link | None = None
        self.listener: Link | None = None
        self.crowd: Crowd | None = None
        self.context: Cell[State] | None = None


def crowd(link: Link) -> borrow[Crowd]:
    core = raw_at(link.core, 0)
    if core.crowd is None:
        core.crowd = Crowd()
    return core.crowd


class Work[T](Job):
    def __init__(self, frame: own[Generator[None, None, T]], answer: Raw[T], core: Raw[Core]) -> None:
        self.frame: Generator[None, None, T] = frame
        self.answer: Raw[T] = answer
        self.core: Raw[Core] = core

    def __del__(self: inout[Self]) -> None:
        if raw_at(self.core, 0).is_full:
            raw_drop(self.answer, 0)
        raw_free(self.answer)

    def step(self: inout[Self]) -> bool:
        if self.frame.step():
            return False
        raw_put(self.answer, 0, self.frame.answer())
        raw_at(self.core, 0).is_full = True
        return True


class Collect[T](Job):
    def __init__(self, make: own[Callable[[], T]], answer: Raw[T], core: Raw[Core]) -> None:
        self.make: Callable[[], T] = make
        self.answer: Raw[T] = answer
        self.core: Raw[Core] = core

    def __del__(self: inout[Self]) -> None:
        if raw_at(self.core, 0).is_full:
            raw_drop(self.answer, 0)
        raw_free(self.answer)

    def step(self: inout[Self]) -> bool:
        raw_put(self.answer, 0, self.make())
        raw_at(self.core, 0).is_full = True
        return True


class Loop:
    def __init__(self) -> None:
        self.is_running: bool = False
        self.throws: bool = False
        self.count: int = 0
        self.current: Link | None = None
        self.exit: Link | None = None
        self.ready: list[tuple[Link, Link | None]] = []
        self.live: list[Link] = []
        self.timers: list[tuple[float, int, Link]] = []


LOOP: Loop = Loop()


class Ended:
    def __init__(self, link: Link) -> None:
        self.link: Link = link

    def __waits__(self) -> bool:
        return holds_up(self.link)

    def __woken__(self) -> None:
        woken()
        settled(self.link)


class Pause:
    def __init__(self, until: Link | None) -> None:
        self.until: Link | None = until

    def __waits__(self) -> bool:
        return True

    def __woken__(self) -> None:
        woken()
        if self.until is not None:
            settled(self.until)


@handle
class Task[T]:
    def __init__(self, link: Link, answer: Raw[T]) -> None:
        self.link: Link = link
        self.answer: Raw[T] = answer

    @inner
    def __share__(self) -> Task[T]:
        return Task(self.link, self.answer)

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
        return raw_at(self.link.core, 0).number == raw_at(other.link.core, 0).number

    def __await__(self) -> Generator[None, None, T]:
        if self.__waits__():
            yield
        return self.__woken__()

    @inner
    def __waits__(self) -> bool:
        return holds_up(self.link)

    @inner
    def __woken__(self) -> T:
        woken()
        return self.result()

    @inner
    def __wait__(self) -> Ended:
        return Ended(self.link)

    def done(self) -> bool:
        return state_of(self.link) != WAITING

    def cancelled(self) -> bool:
        return state_of(self.link) == CANCELLED

    def cancel(self) -> bool:
        return cancel(self.link)

    def cancelling(self) -> int:
        return raw_at(self.link.core, 0).requests

    def uncancel(self) -> int:
        core = raw_at(self.link.core, 0)
        if core.requests > 0:
            core.requests -= 1
        return core.requests

    def result(self) -> T:
        settled(self.link)
        if raw_at(self.link.core, 0).is_full and raw_shares(self.answer):
            return raw_copy(raw_at(self.answer, 0))
        if not raw_at(self.link.core, 0).is_full:
            raise RuntimeError("the result of this task was taken before")
        raw_at(self.link.core, 0).is_full = False
        return raw_take(self.answer, 0)

    def exception(self) -> BaseException | None:
        core = raw_at(self.link.core, 0)
        if core.state == WAITING:
            raise InvalidStateError("Exception is not set.")
        if core.state == CANCELLED:
            settled(self.link)
        return core.error


def made(kind: int) -> Link:
    global LOOP
    core: Raw[Core] = raw_new(1)
    LOOP.count += 1
    raw_put(core, 0, Core(kind, LOOP.count))
    return Link(core)


def state_of(link: Link) -> int:
    return raw_at(link.core, 0).state


def settled(link: Link) -> None:
    core = raw_at(link.core, 0)
    if core.state == WAITING:
        raise InvalidStateError("Result is not set.")
    error = core.error
    if error is not None:
        if core.state == CANCELLED:
            core.error = None
        raise error
    if core.state == CANCELLED:
        raise CancelledError()


def soon(link: Link, source: Link | None = None) -> None:
    global LOOP
    LOOP.ready.append((link, source))


def tell(link: Link, waiter: Link) -> None:
    if raw_at(waiter.core, 0).kind == TASK:
        soon(waiter)
    else:
        soon(waiter, link)


def listen(link: Link, waiter: Link) -> None:
    core = raw_at(link.core, 0)
    if core.state != WAITING:
        tell(link, waiter)
    elif core.listener is None:
        core.listener = waiter
    else:
        crowd(link).told.append(waiter)


def left_alone(place: int) -> None:
    global LOOP
    last = LOOP.live.pop()
    if place < len(LOOP.live):
        raw_at(last.core, 0).place = place
        LOOP.live[place] = last


def living() -> list[Link]:
    return sorted(LOOP.live, key=lambda link: raw_at(link.core, 0).number)


def settle(link: Link, state: int) -> None:
    global LOOP
    core = raw_at(link.core, 0)
    if core.state != WAITING:
        return
    core.state = state
    if core.kind == TASK:
        left_alone(core.place)
    listener = core.listener
    if listener is None:
        return
    core.listener = None
    tell(link, listener)
    if core.crowd is not None:
        for waiter in exchanged(crowd(link).told, []):
            tell(link, waiter)


def fail(link: Link, error: own[BaseException]) -> None:
    core = raw_at(link.core, 0)
    if core.state == WAITING:
        core.error = error
        settle(link, FAILED)


def wait_on(link: Link) -> None:
    global LOOP
    current = LOOP.current
    if current is not None:
        if raw_at(link.core, 0).number == raw_at(current.core, 0).number:
            raise RuntimeError("Task cannot await on itself")
        listen(link, current)
        raw_at(current.core, 0).waits_on = link


def holds_up(link: Link) -> bool:
    if state_of(link) != WAITING:
        return False
    wait_on(link)
    return True


def woken() -> None:
    if LOOP.throws:
        thrown()


def thrown() -> None:
    global LOOP
    LOOP.throws = False
    current = LOOP.current
    if current is not None:
        core = raw_at(current.core, 0)
        if core.throws:
            core.throws = False
            raise CancelledError()


def cancel(link: Link) -> bool:
    core = raw_at(link.core, 0)
    if core.state != WAITING:
        return False
    if core.kind == TASK:
        core.requests += 1
        on = core.waits_on
        if on is None or not cancel(on):
            core.is_asked = True
        return True
    if core.kind == GATHER:
        is_any = False
        for part in crowd(link).parts:
            if cancel(part):
                is_any = True
        if is_any:
            core.is_asked = True
        return is_any
    settle(link, CANCELLED)
    return True


def told(outer: Link, part: Link) -> None:
    whole = raw_at(outer.core, 0)
    if whole.state != WAITING:
        return
    if whole.kind == FUTURE:
        return settle(outer, DONE)
    if whole.kind == GROUP:
        return left_group(outer, part)
    whole.left -= 1
    core = raw_at(part.core, 0)
    if whole.requests == 0:
        error = core.error
        if error is not None:
            return fail(outer, raw_copy(error))
        if core.state == CANCELLED:
            return fail(outer, CancelledError())
    if whole.left == 0:
        if whole.is_asked:
            return fail(outer, CancelledError())
        job, whole.job = whole.job, None
        if job is not None:
            try:
                job.step()
            except RuntimeError as error:
                whole.job = job
                return fail(outer, error)
        whole.job = job
        settle(outer, DONE)


def left_group(group: Link, part: Link) -> None:
    whole = raw_at(group.core, 0)
    dropped(crowd(group).parts, part)
    until = crowd(group).until
    if until is not None and not crowd(group).parts:
        settle(until, DONE)
    core = raw_at(part.core, 0)
    error = core.error
    if core.state == CANCELLED or error is None:
        return
    crowd(group).errors.append(raw_copy(error))
    parent = whole.waits_on
    if parent is not None and not whole.throws and not whole.is_asked:
        aborted(group)
        whole.is_asked = True
        cancel(parent)


def aborted(group: Link) -> None:
    whole = raw_at(group.core, 0)
    whole.throws = True
    for part in crowd(group).parts.copy():
        cancel(part)


def dropped(links: inout[list[Link]], link: Link) -> None:
    number = raw_at(link.core, 0).number
    for at in range(len(links)):
        if raw_at(links[at].core, 0).number == number:
            links.pop(at)
            return


def fired(link: Link) -> None:
    core = raw_at(link.core, 0)
    if core.state != WAITING:
        return
    settle(link, DONE)
    task = core.waits_on
    if core.kind == LIMIT and task is not None:
        cancel(task)


def waited(link: Link) -> Generator[None, None, None]:
    if holds_up(link):
        yield
    woken()
    settled(link)


def stepped(link: Link) -> None:
    global LOOP
    core = raw_at(link.core, 0)
    if core.state != WAITING:
        return
    core.waits_on = None
    if core.is_asked:
        core.is_asked = False
        core.throws = True
    if core.job is None:
        return
    if core.throws and not core.is_started:
        return settle(link, CANCELLED)
    core.is_started = True
    LOOP.current = link
    LOOP.throws = core.throws
    state = WAITING
    is_apart = core.context is not None or running_context() is not None
    before = switched(core.context) if is_apart else None
    try:
        if core.job is not None and core.job.step():
            state = DONE
    except CancelledError as error:
        core.error = error
        state = CANCELLED
    except BaseException as error:
        if isinstance(error, (SystemExit, KeyboardInterrupt)):
            LOOP.exit = link
        core.error = error
        state = FAILED
    LOOP.current = None
    if is_apart or running_context() is not None:
        core.context = switched(before)
    if state == DONE and core.is_asked:
        state = CANCELLED
    if state != WAITING:
        return settle(link, state)
    on = core.waits_on
    if on is None:
        soon(link)
    elif core.is_asked and cancel(on):
        core.is_asked = False


def is_sooner(left: tuple[float, int, Link], right: tuple[float, int, Link]) -> bool:
    return left[0] < right[0] or (left[0] == right[0] and left[1] < right[1])


def later(delay: float, link: Link) -> None:
    global LOOP
    LOOP.count += 1
    timers = LOOP.timers
    timers.append((monotonic() + delay, LOOP.count, link))
    at = len(timers) - 1
    while at > 0:
        above = (at - 1) // 2
        if not is_sooner(timers[at], timers[above]):
            return
        timers[at], timers[above] = timers[above], timers[at]
        at = above


def next_timer(timers: inout[list[tuple[float, int, Link]]]) -> Link:
    last = timers.pop()
    if not timers:
        return last[2]
    first = timers[0]
    timers[0] = last
    at = 0
    while True:
        below = 2 * at + 1
        if below >= len(timers):
            return first[2]
        if below + 1 < len(timers) and is_sooner(timers[below + 1], timers[below]):
            below += 1
        if not is_sooner(timers[below], timers[at]):
            return first[2]
        timers[at], timers[below] = timers[below], timers[at]
        at = below


def turn(is_waiting: bool) -> None:
    global LOOP
    while LOOP.timers and state_of(LOOP.timers[0][2]) != WAITING:
        next_timer(LOOP.timers)
    if is_waiting and not LOOP.ready:
        wait = LOOP.timers[0][0] - monotonic() if LOOP.timers else 3600.0
        if wait > 0.0:
            pause(wait)
    if LOOP.timers:
        now = monotonic()
        while LOOP.timers and LOOP.timers[0][0] <= now:
            soon(next_timer(LOOP.timers))
    ready, LOOP.ready = LOOP.ready, []
    LOOP.ready.reserve(len(ready))
    for entry in ready:
        if entry[1] is not None:
            told(entry[0], entry[1])
        elif raw_at(entry[0].core, 0).kind == TASK:
            stepped(entry[0])
        else:
            fired(entry[0])


def create_task[T](coro: own[Generator[None, None, T]], *, name: str | None = None) -> Task[T]:
    global LOOP
    if not LOOP.is_running:
        raise RuntimeError("no running event loop")
    link = made(TASK)
    answer: Raw[T] = raw_new(1)
    core = raw_at(link.core, 0)
    core.job = Work(coro, answer, link.core)
    core.place = len(LOOP.live)
    core.context = copied_context()
    LOOP.live.append(link)
    soon(link)
    return Task(link, answer)


@waits
def run[T](main: own[Generator[None, None, T]]) -> T:
    global LOOP
    if LOOP.is_running:
        raise RuntimeError("asyncio.run() cannot be called from a running event loop")
    LOOP.is_running = True
    is_told = False
    task = create_task(main)
    interrupt_held(True)
    while not until_done(task.link):
        if is_told:
            break
        is_told = True
        cancel(task.link)
    exit, LOOP.exit = LOOP.exit, None
    ended = gathering(living(), True)
    for link in living():
        cancel(link)
    until_done(ended)
    for _ in range(4):
        turn(False)
    LOOP.is_running = False
    LOOP.ready = []
    LOOP.timers = []
    left = living()
    LOOP.live = []
    while left:
        closed(left.pop())
    if exit is not None:
        settled(exit)
    interrupt_held(False)
    if is_told and task.cancelled():
        raise KeyboardInterrupt()
    return task.result()


def until_done(link: Link) -> bool:
    while state_of(link) == WAITING and LOOP.exit is None:
        turn(True)
        if interrupt_taken():
            return False
    turn(False)
    return True


def closed(link: Link) -> None:
    core = raw_at(link.core, 0)
    job, core.job = core.job, None
    core.waits_on = None
    if job is not None:
        return


def seconds(given: int | float) -> float:
    if isinstance(given, int):
        return float(given)
    return given


def alarm(wait: float) -> Link:
    until = made(FUTURE)
    later(wait, until)
    wait_on(until)
    return until


def sleep(delay: int | float) -> Generator[None, None, None]:
    pause = sleep__only(delay)
    yield
    pause.__woken__()


def sleep__only(delay: int | float) -> Pause:
    wait = seconds(delay)
    return Pause(alarm(wait) if wait > 0.0 else None)


def sleep__2_only[T](delay: int | float, result: own[T]) -> Pause:
    return sleep__only(delay)


def sleep__2[T](delay: int | float, result: own[T]) -> Generator[None, None, T]:
    yield from sleep(delay)
    return result


def gathering(links: list[Link], is_quiet: bool) -> Link:
    outer = made(GATHER)
    whole = raw_at(outer.core, 0)
    whole.requests = 1 if is_quiet else 0
    newest = 0
    for link in links:
        number = raw_at(link.core, 0).number
        if number > newest or all(number != raw_at(known.core, 0).number for known in crowd(outer).parts):
            newest = max(newest, number)
            whole.left += 1
            crowd(outer).parts.append(link)
            listen(link, outer)
    if not links:
        settle(outer, DONE)
    return outer


def gathered[T](links: list[Link], make: own[Callable[[], T]]) -> Task[T]:
    answer: Raw[T] = raw_new(1)
    outer = gathering(links, False)
    job = Collect(make, answer, outer.core)
    if not links:
        job.step()
    core = raw_at(outer.core, 0)
    core.job = job
    return Task(outer, answer)


def nothing() -> None:
    return None


def gather[T](*tasks: Task[T]) -> Task[list[T]]:
    return gathered([task.link for task in tasks], lambda: [task.result() for task in tasks])


def gather__only[T](*tasks: Task[T]) -> Task[None]:
    return gathered([task.link for task in tasks], nothing)


@waits_only
def gather__return_exceptions[T](*tasks: Task[T], return_exceptions: bool) -> Generator[None, None, None]:
    yield from waited(gathering([task.link for task in tasks], return_exceptions))


@unpacked
def gather__2[A, B](a: Task[A], b: Task[B]) -> Task[tuple[A, B]]:
    return gathered([a.link, b.link], lambda: (a.result(), b.result()))


def gather__2_only[A, B](a: Task[A], b: Task[B]) -> Task[None]:
    return gathered([a.link, b.link], nothing)


@unpacked
def gather__3[A, B, C](a: Task[A], b: Task[B], c: Task[C]) -> Task[tuple[A, B, C]]:
    return gathered([a.link, b.link, c.link], lambda: (a.result(), b.result(), c.result()))


def gather__3_only[A, B, C](a: Task[A], b: Task[B], c: Task[C]) -> Task[None]:
    return gathered([a.link, b.link, c.link], nothing)


@unpacked
def gather__4[A, B, C, D](a: Task[A], b: Task[B], c: Task[C], d: Task[D]) -> Task[tuple[A, B, C, D]]:
    return gathered([a.link, b.link, c.link, d.link], lambda: (a.result(), b.result(), c.result(), d.result()))


def gather__4_only[A, B, C, D](a: Task[A], b: Task[B], c: Task[C], d: Task[D]) -> Task[None]:
    return gathered([a.link, b.link, c.link, d.link], nothing)


@unpacked
def gather__5[A, B, C, D, E](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E]) -> Task[tuple[A, B, C, D, E]]:
    return gathered([a.link, b.link, c.link, d.link, e.link], lambda: (a.result(), b.result(), c.result(), d.result(), e.result()))


def gather__5_only[A, B, C, D, E](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E]) -> Task[None]:
    return gathered([a.link, b.link, c.link, d.link, e.link], nothing)


@unpacked
def gather__6[A, B, C, D, E, F](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E], f: Task[F]) -> Task[tuple[A, B, C, D, E, F]]:
    return gathered([a.link, b.link, c.link, d.link, e.link, f.link], lambda: (a.result(), b.result(), c.result(), d.result(), e.result(), f.result()))


def gather__6_only[A, B, C, D, E, F](a: Task[A], b: Task[B], c: Task[C], d: Task[D], e: Task[E], f: Task[F]) -> Task[None]:
    return gathered([a.link, b.link, c.link, d.link, e.link, f.link], nothing)


def finished(link: Link) -> Generator[None, None, None]:
    cancel(link)
    until = made(FUTURE)
    listen(link, until)
    wait_on(until)
    yield
    woken()
    settled(until)


def wait_for[T](fut: Task[T], timeout: int | float | None) -> Generator[None, None, T]:
    if timeout is None:
        return (yield from fut.__await__())
    until = made(FUTURE)
    wait = seconds(timeout)
    if wait > 0.0:
        later(wait, until)
        listen(fut.link, until)
        wait_on(until)
        yield
        try:
            woken()
            settled(until)
        except CancelledError:
            if not fut.done():
                yield from finished(fut.link)
                raise
        settle(until, DONE)
    if fut.done():
        return fut.result()
    yield from finished(fut.link)
    try:
        return fut.result()
    except CancelledError:
        raise TimeoutError()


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
        global LOOP
        core = raw_at(self.link.core, 0)
        task = LOOP.current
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
        global LOOP
        core = raw_at(self.link.core, 0)
        if core.is_started:
            raise self.told("has already been entered")
        core.is_started = True
        core.waits_on = LOOP.current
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
