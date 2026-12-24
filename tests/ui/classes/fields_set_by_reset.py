from typing import Final


class Lexer:
    def __init__(self, text: str):
        """Reads words."""
        self.text = text
        self.reset()

    def reset(self):
        self.at = 0
        self.found = []
        self.limit = len(self.text)

    def add(self, word: str):
        self.found.append(word)
        self.at += 1


class Error(Exception):
    path: Final[str]

    def __init__(self, path: str):
        super().__init__(path)
        self.path = path


def main():
    lexer = Lexer("a b")
    lexer.add("a")
    lexer.reset()
    print(lexer.at, lexer.found, lexer.limit)
    print(Error("p").path)


if __name__ == "__main__":
    main()
