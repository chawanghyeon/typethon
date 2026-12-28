from collections.abc import Callable


class Label:
    def __init__(self, key: str) -> None:
        self.key: str = key

    def text(self) -> str:
        return TEXTS[self.key]

    def name(self) -> str:
        return self.key


def applied(f: Callable[[], str]) -> str:
    return "<" + f() + ">"


def last(labels: list[Label]) -> str:
    label = labels[-1]
    return applied(label.text)


NAMES = [applied(label.name) for label in [Label("a"), Label("b")]]
SHOWN = [applied(label.text) for label in [Label("a"), Label("b")]]
LAST = [last([Label("a"), Label("b")])]
TEXTS = {"a": "first", "b": "second"}
AFTER = [applied(label.text) for label in [Label("a"), Label("b")]]


def main() -> None:
    print(NAMES, SHOWN, LAST, TEXTS, AFTER)


if __name__ == "__main__":
    main()
