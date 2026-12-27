def ends(command: str) -> bool:
    return command == "stop" or "quit"


def small(value: int) -> bool:
    return value == 1 or 2 or 3


def main() -> None:
    for command in ["go", "stop", "quit"]:
        print(command, ends(command))
    print(small(1), small(3), small(4))


if __name__ == "__main__":
    main()
