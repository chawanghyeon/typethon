from enum import StrEnum


class Mode(StrEnum):
    FAST = "fast"

    def __str__(self) -> str:
        return "mode:" + self.value


def main() -> None:
    print(Mode.FAST)


if __name__ == "__main__":
    main()
