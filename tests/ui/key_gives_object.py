from dataclasses import dataclass


@dataclass
class Box:
    s: str


def f(xs: list[str]) -> None:
    print(sorted(xs, key=lambda s: Box(s)))


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()
