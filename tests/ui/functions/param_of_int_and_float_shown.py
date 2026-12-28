def row(name: str, value) -> str:
    return f"{name:<8}{value}"


def styled(name: str, width=0) -> str:
    return f"{name}: " + str(width) + "px"


def told(value) -> None:
    print("value", value)


def noted(value=None) -> str:
    return "-" if value is None else str(value)


def half(value) -> float:
    return value / 2


def main() -> None:
    print(row("items", 3))
    print(row("mean", 2.5))
    print(styled("left"), styled("middle", 1.5), styled("right", width=2.25))
    told(7)
    told(0.5)
    print(noted(), noted(4), noted(4.5))
    print(half(3), half(2.5))


if __name__ == "__main__":
    main()
