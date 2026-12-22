def point(x: int, **extra: int) -> int:
    return x + len(extra)


def main() -> None:
    print(point(1, x=2))


if __name__ == "__main__":
    main()
