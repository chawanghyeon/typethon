from collections.abc import Iterable


def show(names: Iterable[str]) -> str:
    return "+".join(sorted(names))


def main() -> None:
    e: dict[str, int] = {"k": 1, "b": 2}
    print(show(e.keys()), len(e.items()))
    print(show(e))


if __name__ == "__main__":
    main()
