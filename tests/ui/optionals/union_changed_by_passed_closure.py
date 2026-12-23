from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Named:
    name: str


@dataclass
class Sized:
    size: int


def run(f: Callable[[], int]) -> int:
    return f()


def main() -> None:
    shape: Named | Sized = Named("a name long enough to live on the heap")

    def flip() -> int:
        nonlocal shape
        shape = Sized(4096)
        return 1

    if isinstance(shape, Named):
        print(run(flip))
        print(shape.name)


if __name__ == "__main__":
    main()
