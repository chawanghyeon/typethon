from collections.abc import Callable


class Reader:
    def feed(self, text: str) -> None:
        for word in text.split():
            self.found(word, len(word))

    def found(self, word, size) -> None:
        pass


class Printer(Reader):
    def found(self, word, size) -> None:
        print(word, size)


def halves(text: str):
    if not text:
        return None, None
    if text[0] == " ":
        return None, text
    return text, 1 if len(text) > 3 else None


def split(text: str):
    if not text:
        return None, None
    if text[0] == " ":
        return None, text
    return text, None


def nothing():
    return None, 1


def each(xs: list[int], shown: Callable[[int], str]) -> None:
    for x in xs:
        print(shown(x))


def double(x):
    return str(x * 2)


def main() -> None:
    Printer().feed("a few words")
    print(split("a"), split(" b"))
    print(halves("a"), nothing())
    each([1, 2], double)
    out = []
    add = out.append
    add("q")
    out.append("r")
    print(out)


if __name__ == "__main__":
    main()
