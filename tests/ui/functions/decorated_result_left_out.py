from contextlib import contextmanager
from functools import lru_cache


@lru_cache(maxsize=None)
def steps(n: int):
    if n < 2:
        return 1
    return steps(n - 1) + steps(n - 2)


@contextmanager
def section(name: str):
    print(f"begin {name}")
    try:
        yield name.upper()
    finally:
        print(f"end {name}")


@contextmanager
def quiet():
    print("quiet")
    yield


def main() -> None:
    print(steps(10))
    with section("setup") as title:
        print(title, len(title))
    with quiet():
        print("inside")


if __name__ == "__main__":
    main()
