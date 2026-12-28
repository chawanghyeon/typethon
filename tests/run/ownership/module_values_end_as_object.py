from collections.abc import Callable

from typethon import own


class App:
    def __init__(self, name: str, on_close: own[Callable[[str], None]]) -> None:
        self.name: str = name
        self.items: list[str] = []
        self.on_close: Callable[[str], None] = on_close

    def __del__(self) -> None:
        self.on_close(self.name)


def closed(name: str) -> None:
    print("closed", name)


APP = App("shop", closed)


def counted(name: str) -> None:
    print("closed", name, "beside", APP.name, len(APP.items))


def main() -> None:
    global APP
    APP.items.append("pen")
    other = App("stall", counted)
    print("end", other.name)


if __name__ == "__main__":
    main()
