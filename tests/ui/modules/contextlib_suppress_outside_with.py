import contextlib


def main() -> None:
    guard = contextlib.suppress(ValueError)
    print(guard)


if __name__ == "__main__":
    main()
