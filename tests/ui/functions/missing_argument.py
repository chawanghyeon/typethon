def f(x: int, y: int = 0) -> None:
    print(x, y)


def main() -> None:
    f(y=1)


if __name__ == "__main__":
    main()
