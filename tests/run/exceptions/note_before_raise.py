from collections.abc import Callable


class Lost(Exception):
    def __init__(self, name: str, code: int) -> None:
        super().__init__(f"{name} lost")
        self.name: str = name
        self.code: int = code


class Plain(Exception):
    pass


def find(name: str, tell: Callable[[str], None]) -> int:
    problem = Lost(name, 3)
    problem.add_note(f"asked for {problem.name}")
    tell("between")
    problem.add_note("twice")
    raise problem


def wrap(name: str) -> int:
    try:
        return find(name, print)
    except Lost as e:
        other = Plain(f"wrapped {e.code}")
        for i in range(2):
            print(i)
        other.add_note(f"because of {type(e).__name__}")
        raise other from e


def simple(n: int) -> int:
    if n > 1:
        wrong = ValueError("too many")
        wrong.add_note(f"n is {n}")
        raise wrong
    return n


def main() -> None:
    try:
        wrap("key")
    except Plain as e:
        print(e, e.__notes__, repr(e.__cause__))
        cause = e.__cause__
        if cause is not None:
            print(cause.__notes__, cause)
    try:
        try:
            simple(2)
        finally:
            print("done")
    except ValueError as e:
        print(e, e.__notes__)
    try:
        find("x", lambda t: print(int(t) if t == "between" else t))
    except Lost as e:
        print("no", e)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
