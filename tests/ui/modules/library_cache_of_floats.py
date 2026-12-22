from functools import cache


@cache
def half(x: float) -> float:
    return x / 2


def main() -> None:
    print(half(3.0))


if __name__ == "__main__":
    main()
