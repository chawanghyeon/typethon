class Failure(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name: str = name

    def __del__(self) -> None:
        print("gone", self.name)


class Quit(SystemExit):
    def __init__(self, reason: str, code: int) -> None:
        super().__init__(code)
        self.reason: str = reason


def held() -> None:
    errors: list[Exception] = []
    others: dict[str, Exception] = {}
    try:
        raise Failure("caught")
    except Failure as err:
        errors.append(err)
        others["x"] = err
        err.add_note("seen")
        print(getattr(err, "__notes__", []), hasattr(others["x"], "__notes__"))
    errors.clear()
    print("cleared", others["x"], len(getattr(others["x"], "__notes__", [])))
    others.clear()
    print("left")


def last_failure(names: list[str]) -> None:
    last: KeyError | None = None
    for name in names:
        try:
            raise KeyError(name)
        except KeyError as err:
            last = err
    raise RuntimeError("gave up") from last


def main() -> None:
    held()
    for names in [["a", "b"], list[str]()]:
        try:
            last_failure(names)
        except RuntimeError as err:
            print(err, repr(err.__cause__), err.args)
    try:
        raise Quit("done", 3)
    except Quit as err:
        print(err.reason, err.code, err.args, repr(err))
    print("%s %s" % (ValueError(1, "a").args, ValueError("x", 2).args))  # noqa: UP031


if __name__ == "__main__":
    main()
