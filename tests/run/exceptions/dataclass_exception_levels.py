from dataclasses import dataclass

limit = 5


@dataclass
class ApiError(Exception):
    code: int
    path: str = "/"


class NotFound(ApiError):
    def where(self) -> str:
        return f"no {self.path}"


@dataclass
class Late(NotFound):
    seconds: int = 30


@dataclass
class Missing(ApiError):
    code: int = 404
    path: str = "/missing"
    name: str = "?"


@dataclass
class TooMany(Exception):
    limit: int
    over: bool = False

    def __post_init__(self) -> None:
        self.over = self.limit > limit


def ask(n: int) -> None:
    if n == 0:
        raise ApiError(500)
    if n == 1:
        raise NotFound(404, "/a")
    if n == 2:
        raise Late(408, seconds=5)
    if n == 3:
        raise Missing()
    if n == 4:
        raise Missing(410, name="x")
    raise TooMany(limit=n)


def main() -> None:
    for n in range(7):
        try:
            ask(n)
        except Late as e:
            print(repr(e), e.where(), e.seconds)
        except NotFound as e:
            print(repr(e), e.where())
        except ApiError as e:
            print(repr(e), e.code, e.path)
        except TooMany as e:
            print(e.limit, e.over, limit)


if __name__ == "__main__":
    main()
