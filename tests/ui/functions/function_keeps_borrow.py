import json
from collections.abc import Callable


def twice(f: Callable[[], str]) -> str:
    return f() + f()


class Hook:
    def __init__(self) -> None:
        self.data: dict[str, int] = {"a": 1}

    def go(self, c: bool) -> None:
        body = self.data
        if c:

            def one() -> str:
                return json.dumps(body, indent=1)

            job = one
        else:

            def two() -> str:
                return json.dumps(body, sort_keys=True)

            job = two
        print(job())
        print(twice(job))


def main() -> None:
    def dump(v: dict[str, int]) -> str:
        return json.dumps(v)

    print(dump({"b": 1, "a": 2}))

    def f(x: int, y: int = 2) -> int:
        return x + y

    print(f(1), f(3, 4))
    Hook().go(True)
    Hook().go(False)


if __name__ == "__main__":
    main()
