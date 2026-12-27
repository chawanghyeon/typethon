class Quit(SystemExit):
    def __init__(self, reason: str, code: int) -> None:
        super().__init__(code)
        self.reason: str = reason


class Plain(SystemExit):
    pass


def leave(kind: int) -> None:
    if kind == 0:
        raise Plain("three")
    if kind == 1:
        raise Plain("text")
    if kind == 2:
        raise Plain
    raise Quit("done", kind - 3)


def main() -> None:
    for kind in range(5):
        try:
            leave(kind)
        except Quit as e:
            print(e.reason, e, repr(e))
        except Plain as e:
            print(e, repr(e))
    leave(3)
    print("not reached")


if __name__ == "__main__":
    main()
