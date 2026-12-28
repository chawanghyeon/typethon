from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(order=True)
class Ranked(Generic[T]):
    value: T
    label: str


def main() -> None:
    print(Ranked(1, "a") < Ranked(2, "a"))


if __name__ == "__main__":
    main()
