class Reader:
    def read(self):
        raise NotImplementedError


class TextReader(Reader):
    def read(self):
        return "text"


class CountReader(Reader):
    def read(self):
        return 3


def main() -> None:
    print(TextReader().read(), CountReader().read())


if __name__ == "__main__":
    main()
