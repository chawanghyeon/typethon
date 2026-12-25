import time


def half(x: float) -> float:
    return x / 2


def shown(t: int | float) -> str:
    return str(half(t))


def pause(t: int | float | str) -> float:
    if isinstance(t, int) or isinstance(t, float):
        return half(t)
    return 0.0


def main() -> None:
    time.sleep(0)
    print(shown(1), shown(1.5), pause(0), pause("a"))


if __name__ == "__main__":
    main()
