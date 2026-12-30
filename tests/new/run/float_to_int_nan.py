def fail(n: float) -> None:
    print(int(n))


def main() -> None:
    fail(1e999 - 1e999)


if __name__ == "__main__":
    main()
