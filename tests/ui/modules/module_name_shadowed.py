from time import monotonic


def passed(time: float) -> float:
    return monotonic() - time


def main() -> None:
    print(passed(monotonic()) >= 0)


if __name__ == "__main__":
    main()
