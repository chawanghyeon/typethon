from typing import NoReturn, Self

from typethon import borrow, inout, own


def raw_step[T](frame: Raw[T]) -> bool: ...


def raw_given[T](frame: Raw[T]) -> T: ...


def raw_has_given[T](frame: Raw[T]) -> bool: ...


def raw_throw[T](frame: Raw[T]) -> bool: ...


def raw_slot[T]() -> Raw[T]: ...


def raw_has_answer[T](frame: Raw[T]) -> bool: ...


def raw_answer[T, R](frame: Raw[T]) -> R: ...


def raw_finish[T](frame: Raw[T]) -> None: ...


def raw_end[T](frame: Raw[T]) -> None: ...


class Generator[T, R]:
    def __init__(self) -> None:
        self.frame: Raw[T] = raw_none()

    @inner
    def __del__(self: inout[Self]) -> None:
        raw_end(self.frame)

    @inner
    def step(self: inout[Self]) -> bool:
        return raw_step(self.frame)

    @inner
    def given(self: inout[Self]) -> T:
        return raw_given(self.frame)

    @inner
    def taken(self: inout[Self]) -> T:
        if raw_step(self.frame):
            return raw_given(self.frame)
        raise StopIteration()

    def close(self: inout[Self]) -> None:
        try:
            if raw_throw(self.frame):
                raise RuntimeError("generator ignored GeneratorExit")
        except GeneratorExit:
            pass

    @inner
    def has_answer(self) -> bool:
        return raw_has_answer(self.frame)

    @inner
    def answer(self: inout[Self]) -> R:
        return raw_answer(self.frame)

    @inner
    def forget(self: inout[Self]) -> None:
        if raw_has_answer(self.frame):
            unread: R = raw_answer(self.frame)


class AsyncGenerator[T]:
    def __init__(self) -> None:
        self.frame: Raw[T] = raw_none()

    @inner
    def __del__(self: inout[Self]) -> None:
        raw_end(self.frame)

    @inner
    def step(self: inout[Self]) -> bool:
        return raw_step(self.frame)

    @inner
    def has_given(self) -> bool:
        return raw_has_given(self.frame)

    @inner
    def given(self: inout[Self]) -> T:
        return raw_given(self.frame)

    def __anext__(self: inout[Self]) -> Generator[None, T]:
        while raw_step(self.frame):
            if raw_has_given(self.frame):
                return raw_given(self.frame)
            yield
        raise StopAsyncIteration()

    def aclose(self: inout[Self]) -> Generator[None, None]:
        try:
            more = raw_throw(self.frame)
            while more:
                if raw_has_given(self.frame):
                    raise RuntimeError("async generator ignored GeneratorExit")
                yield
                more = raw_step(self.frame)
        except GeneratorExit:
            pass


def widened[S, R, T](items: own[Generator[S, R]]) -> Generator[T, None]:
    for item in items:
        yield item


def steps_asked[S, T](items: inout[S]) -> Generator[T, None]:
    for item in items:
        yield item


def steps_lent[T, R](items: inout[Generator[T, R]]) -> Generator[T, None]:
    while items.step():
        yield items.given()


def no_more() -> NoReturn:
    raise StopIteration()


def fail_closed() -> NoReturn:
    is_thrown: Raw[int] = raw_slot()
    if raw_take(is_thrown, 2) == 0:
        raise GeneratorExit()
    raw_put(is_thrown, 2, 0)
    thrown: Raw[BaseException] = raw_slot()
    raise raw_take(thrown, 0)


def entered[T, R](held: inout[Generator[Raw[T], R]]) -> borrow[T]:
    if held.step():
        return raw_at(held.given(), 0)
    raise RuntimeError("generator didn't yield")


def left[T, R](held: inout[Generator[Raw[T], R]]) -> None:
    if held.step():
        raise RuntimeError("generator didn't stop")


def put_thrown(error: own[BaseException]) -> None:
    is_thrown: Raw[int] = raw_slot()
    raw_put(is_thrown, 2, 1)
    thrown: Raw[BaseException] = raw_slot()
    raw_put(thrown, 0, error)


def thrown_on[T, R](held: inout[Generator[T, R]], error: own[BaseException]) -> bool:
    put_thrown(error)
    return raw_throw(held.frame)


def left_by[T, R](held: inout[Generator[Raw[T], R]], error: own[BaseException]) -> None:
    if isinstance(error, StopIteration):
        stopped_by(held, error)
    elif thrown_on(held, error):
        raise RuntimeError("generator didn't stop after throw()")


@rare
def stopped_by[T, R](held: inout[Generator[Raw[T], R]], error: own[BaseException]) -> None:
    try:
        is_given = thrown_on(held, error)
    except RuntimeError as failed:
        cause = failed.__cause__
        if isinstance(cause, StopIteration) and str(failed) == "generator raised StopIteration":
            raise cause
        raise
    if is_given:
        raise RuntimeError("generator didn't stop after throw()")


@rare
def fail_linked(text: str, error: own[BaseException]) -> NoReturn:
    failed = RuntimeError(text)
    failed.__context__ = error
    cause_error(failed, error)
    raise failed


def fail_stopped(error: own[BaseException]) -> NoReturn:
    fail_linked("generator raised StopIteration", error)


def fail_stopped_wait(error: own[BaseException]) -> NoReturn:
    fail_linked("coroutine raised StopIteration", error)


def fail_stopped_async(error: own[BaseException]) -> NoReturn:
    fail_linked("async generator raised StopIteration", error)


def fail_stopped_each(error: own[BaseException]) -> NoReturn:
    fail_linked("async generator raised StopAsyncIteration", error)


def fail_uneven(at: int, is_longer: bool) -> bool:
    others = "argument 1" if at == 1 else f"arguments 1-{at}"
    how = "longer" if is_longer else "shorter"
    raise ValueError(f"zip() argument {at + 1} is {how} than {others}")


def fail_unasked() -> NoReturn:
    raise StopAsyncIteration()


def entered_wait[T](held: inout[AsyncGenerator[Raw[T]]], is_given: bool) -> borrow[T]:
    if is_given:
        return raw_at(held.given(), 0)
    raise RuntimeError("generator didn't yield")


def left_wait(is_given: bool) -> None:
    if is_given:
        raise RuntimeError("generator didn't stop")


def thrown_wait(is_given: bool) -> None:
    if is_given:
        raise RuntimeError("generator didn't stop after athrow()")


def thrown_into[T](held: inout[AsyncGenerator[Raw[T]]], error: own[BaseException]) -> bool:
    put_thrown(error)
    return raw_throw(held.frame)
