from enum import IntEnum


class Status(IntEnum):
    OK = 0
    BAD = 3


def failures(rows: list[int]) -> int:
    return sum(1 for n in rows if n < 0)


def checked(status: Status) -> None:
    raise SystemExit(status)


def main() -> None:
    try:
        checked(Status.BAD)
    except SystemExit as e:
        print(e.code == 3)
    failed = failures([1, 2, 3])
    print("failed", failed)
    stop = SystemExit(failed > 1)
    print(stop.code == 0)
    raise SystemExit(failed > 0)


if __name__ == "__main__":
    main()
