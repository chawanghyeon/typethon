class Status(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"status {code}")
        self.code: int = code


class Missing(Status):
    def __init__(self, path: str) -> None:
        super().__init__(404)
        self.path: str = path


def ask(code: int) -> None:
    try:
        raise Status(code)
    except Status as e:
        e.add_note(f"asked for {e.code}")
        e.add_note("again")
        print(e.code, e.__notes__)
        raise


def find(path: str) -> None:
    try:
        raise Missing(path)
    except Missing as e:
        e.add_note(e.path)
        raise e


def replaced() -> None:
    try:
        raise Status(1)
    except Status as e:
        e.add_note("the cause")
        raise ValueError("other") from e


def nested() -> None:
    try:
        raise Status(2)
    except Status as outer:
        try:
            raise KeyError("inner")
        except KeyError:
            outer.add_note("from the inner handler")
        print(outer, outer.__notes__)


def main() -> None:
    try:
        ask(404)
    except Status as e:
        print(e.code, e, e.__notes__)
    try:
        ask(500)
    except Exception as e:
        print(repr(e), e.__notes__)
    try:
        find("/a")
    except Status as e:
        e.add_note("seen as the base")
        print(e.code, e.__notes__)
    try:
        replaced()
    except ValueError as e:
        cause = e.__cause__
        if cause is not None:
            print(cause, cause.__notes__)
    nested()


if __name__ == "__main__":
    main()
