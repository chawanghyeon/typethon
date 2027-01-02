def told(name: str, /, **more: int) -> str:
    return f"{name} {more}"


def main() -> None:
    print(told("a", name=1, b=2), told("c"))


if __name__ == "__main__":
    main()
