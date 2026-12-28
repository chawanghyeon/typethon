class Slot:
    def __init__(self) -> None:
        self.text: str | None = "start"


def after_each_way(texts: list[str]) -> None:
    held: str | None = "first"
    for text in texts:
        try:
            number = int(text)
        except ValueError:
            held = None
            break
        else:
            held = str(number)
        finally:
            if text == "3":
                held = None
        print("round", held)
    print("end", held)


def field(slot_text: str) -> None:
    slot = Slot()
    try:
        slot.text = slot_text * 2
    finally:
        if len(slot_text) == 3:
            slot.text = None
    print("field", slot.text)


def member(text: str) -> None:
    kept: int | str = 1
    try:
        kept = text + "!"
    finally:
        if text == "7":
            kept = len(text)
    print("member", kept)


def known_after(text: str) -> int:
    found: str | None = None
    try:
        print(len(text))
    finally:
        found = text + "?"
    return len(found)


def main() -> None:
    after_each_way(["1", "2", "x"])
    after_each_way(["1", "3"])
    field("ab")
    field("abc")
    member("6")
    member("7")
    print(known_after("four"))


if __name__ == "__main__":
    main()
