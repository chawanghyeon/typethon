def point(x: int, y: int) -> int:
    return x + y


def main() -> None:
    more: dict[str, int] = {"y": 1}
    print(point(1, **more))


if __name__ == "__main__":
    main()
