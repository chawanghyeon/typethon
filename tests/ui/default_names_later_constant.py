def f(x: int = K) -> int:
    return x


K = 5


def main() -> None:
    print(f())


if __name__ == "__main__":
    main()
