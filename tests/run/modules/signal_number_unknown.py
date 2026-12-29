import signal


def checked(number: int) -> str:
    try:
        return f"signal {int(signal.Signals(number))}"
    except ValueError as e:
        return f"refused: {e}"


def main() -> None:
    for number in (2, 15, 0, 999, -9):
        print(number, checked(number))


if __name__ == "__main__":
    main()
