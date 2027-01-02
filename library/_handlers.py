__all__ = ["handler_chosen", "signal_raised"]


def signal_set(number: int, is_ignored: bool) -> int: ...


def signal_raise(number: int) -> int: ...


def handler_chosen(number: int, is_ignored: bool) -> int:
    return done(signal_set(number, is_ignored))


def signal_raised(number: int) -> None:
    done(signal_raise(number))
