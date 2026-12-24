import sys
from typing import NoReturn


def stop(why: str) -> NoReturn:
    raise ValueError(why)


def pick(k: int) -> str:
    return "a" if k == 1 else "b" if k == 2 else stop("no " + str(k))


def count(xs: list[str], k: int) -> int:
    n = len(xs) if k > 0 else stop("neg")
    label = "k" + (str(k) if k < 5 else stop("big"))
    return n + len(label)


def show(a: str, b: list[int]) -> None:
    print(a, b)


def main() -> None:
    print(pick(1), pick(2))
    print(count(["a", "b"], 3))
    for k in (3, -1, 9):
        try:
            show("x" + str(k), [k, count(["q"] * 3, k)])
            print(pick(k))
        except ValueError as e:
            print("error", e)
    sys.exit(0 if len(pick(1)) > 0 else 1)


if __name__ == "__main__":
    main()
