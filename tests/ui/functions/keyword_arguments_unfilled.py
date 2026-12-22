def point(x: int, y: int = 0, **extra: int) -> int:
    return x + y + len(extra)


def main() -> None:
    more: dict[str, int] = {"z": 1}
    print(point(1, **more))


if __name__ == "__main__":
    main()
