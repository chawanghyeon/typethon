class ShopError(Exception):
    pass


class Missing(ShopError, KeyError):
    pass


class Unknown(ValueError, ShopError):
    pass


class Refused(ShopError, PermissionError):
    def __init__(self, message: str, who: str) -> None:
        super().__init__(message)
        self.who: str = who


class Failure(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"code {code}")
        self.code: int = code


class Slow(Failure, TimeoutError):
    pass


class Slower(Slow):
    pass


def fail(n: int) -> None:
    if n == 0:
        raise Missing("apple")
    if n == 1:
        raise Unknown("pear")
    if n == 2:
        raise Refused("not you", "ann")
    if n == 3:
        raise Slow(5)
    if n == 4:
        raise Slower(6)
    if n == 5:
        raise Failure(7)
    raise ShopError("closed")


def by_second(n: int) -> str:
    try:
        fail(n)
    except KeyError as e:
        return f"key {e}"
    except ValueError as e:
        return f"value {e} {isinstance(e, ShopError)}"
    except OSError as e:
        return f"system {e} {isinstance(e, Failure)} {isinstance(e, ShopError)}"
    except Exception as e:
        return f"other {type(e).__name__} {e}"
    return "none"


def by_first(n: int) -> str:
    try:
        fail(n)
    except ShopError as e:
        return f"shop {e!r} {isinstance(e, LookupError)} {isinstance(e, OSError)}"
    except Failure as e:
        slow = isinstance(e, TimeoutError)
        return f"failure {e.code} {slow} {isinstance(e, ValueError)}"
    return "none"


def by_both(n: int) -> str:
    try:
        try:
            fail(n)
        except (LookupError, ValueError):
            raise
        except PermissionError as e:
            return e.who if isinstance(e, Refused) else "nobody"
    except ShopError as e:
        return f"again {e}"
    except Exception as e:
        return f"outer {e}"
    return "none"


def main() -> None:
    for n in range(7):
        print(by_second(n), "|", by_first(n), "|", by_both(n))


if __name__ == "__main__":
    main()
