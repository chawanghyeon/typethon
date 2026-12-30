from typing import NoReturn, Self

from typethon import inout, own


def raw_step[T](frame: Raw[T]) -> bool: ...


def raw_given[T](frame: Raw[T]) -> T: ...


def raw_has_answer[T](frame: Raw[T]) -> bool: ...


def raw_answer[T, R](frame: Raw[T]) -> R: ...


def raw_finish[T](frame: Raw[T]) -> None: ...


def raw_end[T](frame: Raw[T]) -> None: ...


class Generator[T, R]:
    def __init__(self) -> None:
        self.frame: Raw[T] = raw_none()

    def __del__(self: inout[Self]) -> None:
        raw_end(self.frame)

    def step(self: inout[Self]) -> bool:
        return raw_step(self.frame)

    def given(self: inout[Self]) -> T:
        return raw_given(self.frame)

    def taken(self: inout[Self]) -> T:
        if raw_step(self.frame):
            return raw_given(self.frame)
        raise StopIteration()

    def close(self: inout[Self]) -> None:
        raw_finish(self.frame)

    def has_answer(self) -> bool:
        return raw_has_answer(self.frame)

    def answer(self: inout[Self]) -> R:
        return raw_answer(self.frame)


def no_more() -> NoReturn:
    raise StopIteration()


def fail_closed() -> NoReturn:
    raise GeneratorExit()


def fail_stopped() -> NoReturn:
    raise RuntimeError("generator raised StopIteration")


def fail_uneven(at: int, is_longer: bool) -> bool:
    others = "argument 1" if at == 1 else f"arguments 1-{at}"
    how = "longer" if is_longer else "shorter"
    raise ValueError(f"zip() argument {at + 1} is {how} than {others}")
