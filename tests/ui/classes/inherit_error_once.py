class Reader:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def first(self) -> int:
        if self.text:
            return len(self.text)

    def second(self) -> int:
        return self.text

    def third(self):
        return self.text

    def fourth(self, text) -> int:
        return len(self.text)


class LineReader(Reader):
    def lines(self) -> int:
        return self.first() + self.second() + self.fourth("a")


class PageReader(LineReader):
    def pages(self) -> str:
        return self.third()


def main() -> None:
    page = PageReader("a")
    print(page.pages(), page.lines(), page.first(), page.second(), page.third(), page.fourth("b"))


if __name__ == "__main__":
    main()
