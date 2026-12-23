class AppError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


class Missing(AppError):
    def __init__(self, what: str) -> None:
        super().__init__(404)
        self.what: str = what

    def __str__(self) -> str:
        return "missing " + self.what


class Named(AppError):
    def __repr__(self) -> str:
        return f"<named {self.code}>"


class Loud(Exception):
    def __init__(self, n: int) -> None:
        super().__init__("loud")
        self.n: int = n

    def __str__(self) -> str:
        print("shown")
        return f"n={self.n}"


class Broken(Exception):
    def __init__(self, n: int) -> None:
        super().__init__("broken")
        self.n: int = n

    def __str__(self) -> str:
        raise KeyError("no text")


def fail(kind: int) -> None:
    if kind == 0:
        raise AppError(500)
    if kind == 1:
        raise Missing("x")
    raise Named(7)


def by_base(kind: int) -> None:
    try:
        fail(kind)
    except AppError as e:
        print(repr(e), e.code)
        print(e)
        print(f"text {e}", str(e))


def by_value(kind: int) -> None:
    try:
        fail(kind)
    except Exception as e:
        print(repr(e), e, f"{e}", type(e).__name__)


def main() -> None:
    for kind in range(3):
        by_base(kind)
        by_value(kind)
    try:
        raise Loud(1)
    except Loud as e:
        print("caught", e.n)
    try:
        raise Loud(2)
    except Exception as e:
        print("before")
        print("text", str(e))
    try:
        raise Broken(3)
    except KeyError:
        print("wrong handler")
    except Broken as e:
        print("broken", e.n)
        try:
            print(e)
        except KeyError as k:
            print("no text", k)


if __name__ == "__main__":
    main()
