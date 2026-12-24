import re
import sys

WORD = re.compile(r"\w+").match
SPACE = re.compile(r"\s+").match


class Lexer:
    def __init__(self, text: str) -> None:
        self.text: str = text

    def words(self) -> list[str]:
        out: list[str] = []
        push = out.append
        read = self.word
        write = sys.stdout.write
        for w in self.text.split():
            push(w)
            push(read(w))
        write("x")
        return out

    def word(self, w: str) -> str:
        m = WORD(w)
        return m.group() if m else ""


def main() -> None:
    print(Lexer("a b").words())
    print(SPACE(" x") is None)


if __name__ == "__main__":
    main()
