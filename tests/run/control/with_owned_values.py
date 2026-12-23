from typethon import own


class Source:
    def __init__(self, parts: own[list[str]]) -> None:
        self.parts: list[str] = parts

    def __enter__(self) -> str:
        return ", ".join(self.parts)

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("closed", len(self.parts), exc_type is None)


class Item:
    def __init__(self, label: str) -> None:
        self.label: str = label


class Maker:
    def __init__(self, label: str) -> None:
        self.label: str = label

    def __enter__(self) -> Item:
        return Item(self.label + "!")

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        print("made", self.label)


def lengths() -> list[int]:
    sizes: list[int] = []
    with Source(["a", "bb"]) as text:
        sizes.append(len(text))
        with Source([]) as nothing:
            sizes.append(len(nothing))
    return sizes


def item_label(fail: bool) -> str:
    try:
        with Maker("m") as item:
            if fail:
                raise KeyError("lost")
            return item.label
    except KeyError:
        return "key"


def main() -> None:
    print(lengths())
    print(item_label(False))
    print(item_label(True))


if __name__ == "__main__":
    main()
