from typing import NoReturn


class Callable[F]:
    pass


class Closure[F](Callable[F]):
    pass


def never_called() -> NoReturn:
    raise RuntimeError("this function has no body")
