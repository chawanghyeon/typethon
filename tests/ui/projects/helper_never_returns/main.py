from util import fail


def load(name: str | None) -> int:
    if name is None:
        fail("no name")
    else:
        return len(name)


def main() -> None:
    print(load("ab"))


if __name__ == "__main__":
    main()
