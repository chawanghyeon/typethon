from enum import Enum


class Status(Enum):
    OPEN = "open"
    CLOSED = "closed"


def label(status: Status) -> str:
    if status == "open":
        return "still open"
    return "done" if "closed" == status else "unknown"


def main() -> None:
    print(label(Status.OPEN), label(Status.CLOSED))


if __name__ == "__main__":
    main()
