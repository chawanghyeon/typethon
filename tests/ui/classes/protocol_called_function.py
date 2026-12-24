from typing import Protocol


class Handler(Protocol):
    def __call__(self, text: str, times: int) -> str: ...


def shout(text: str, times: int) -> str:
    return text.upper() * times


def use(h: Handler) -> str:
    return h("a", 2)


def main() -> None:
    table: dict[str, Handler] = {"shout": shout}
    print(table["shout"]("a", 1))
    print(use(shout))


if __name__ == "__main__":
    main()
