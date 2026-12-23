class Note:
    def __init__(self, text: str) -> None:
        self.text: str = text


def release(text: str) -> int:
    note = Note(text)
    words = text.split()
    count = len(words)
    del words
    words = ["again"]
    del note
    return count + len(words)


def drop_all(n: int) -> str:
    label = "x" * n
    items = [label, label + "!"]
    del label, items
    label = "fresh"
    return label


def loop_total(n: int) -> int:
    total = 0
    for i in range(n):
        step = [i, i + 1]
        total += step[1]
        del step
    return total


def main() -> None:
    print(release("a b c"))
    print(drop_all(3))
    print(loop_total(4))
    value = 5
    del value
    value = 6
    print(value)


if __name__ == "__main__":
    main()
