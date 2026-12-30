def fail(n: int) -> None:
    print("before")
    print(n + 9223372036854775807)


def main() -> None:
    fail(1)


if __name__ == "__main__":
    main()
