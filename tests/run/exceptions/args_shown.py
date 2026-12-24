class GetoptError(Exception):
    def __init__(self, msg: str, opt: str = "") -> None:
        self.msg: str = msg
        self.opt: str = opt
        super().__init__(msg, opt)

    def __str__(self) -> str:
        return self.msg


class Refused(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"refused {code}")
        self.code: int = code


class Stored(ValueError):
    def __init__(self, name: str, size: int) -> None:
        self.name: str = name
        self.size: int = size


class Numbered(Exception):
    def __init__(self, number: int) -> None:
        super().__init__(number)
        self.number: int = number


class Empty(Exception):
    def __init__(self) -> None:
        super().__init__()
        self.seen: bool = True


class Plain(Exception):
    def note(self) -> str:
        return f"{self} of {self.args}"


def picked(n: int) -> None:
    if n == 0:
        raise GetoptError("option -q not recognized", "q")
    if n == 1:
        raise Refused(7)
    if n == 2:
        raise Stored("it's", 3)
    if n == 3:
        raise Numbered(5)
    if n == 4:
        raise Empty
    if n == 5:
        raise Plain("just", n)
    raise Plain("one")


def shown(n: int) -> None:
    try:
        picked(n)
    except GetoptError as err:
        print("error:", err.msg, err.args)
        print(str(err.args), repr(err.args), f"{err.args} {err.args!r} {err.args!s}", "%s %s" % (err.args, err))  # noqa: UP031
    except Refused as err:
        print(err.args, err.code)
    except Stored as err:
        print(err.args, len(str(err.args)))
    except Numbered as err:
        print("{} {}".format(err.args, err.number))  # noqa: UP032
    except Empty as err:
        print(err.args, err.seen)
    except Plain as err:
        print(err.args, err.note())


def main() -> None:
    for n in range(7):
        shown(n)


if __name__ == "__main__":
    main()
