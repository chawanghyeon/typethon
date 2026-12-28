from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def noted(name: str) -> Iterator[str]:
    print("open", name)
    yield name.upper()
    print("close", name)


def tried(text: str, tries: int) -> int:
    try:
        return int(text)
    finally:
        for n in range(tries):
            try:
                print("try", n)
                if n == 1:
                    break
                if n == 0:
                    continue
            finally:
                print("tried", n)


def logged(text: str) -> int:
    try:
        return int(text)
    finally:
        with noted(text) as name:
            print("inside", name)


def main() -> None:
    print(tried("7", 3), logged("8"))
    try:
        print(tried("seven", 3))
    except ValueError as e:
        print("value", e)
    try:
        print(logged("eight"))
    except ValueError as e:
        print("value", e)


if __name__ == "__main__":
    main()
