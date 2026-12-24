import re

BLANK = "a"


class Lexer:
    SEP = "-"
    token = re.compile(r"[a-z]+")
    pattern = r"%s-%s" % (BLANK, "x")
    names = dict.fromkeys("abc", 1)
    table = [str(i) for i in range(3)]
    joined = SEP.join(["x", "y"])

    def __init__(self, text: str) -> None:
        self.text: str = text
        self.first: int = self.names["a"]

    def words(self) -> list[str]:
        return self.token.findall(self.text)

    def size(self) -> int:
        return len(self.names) + len(self.table) + len(self.pattern)


class Wide(Lexer):
    token = re.compile(r"[a-z ]+")


class Registry:
    known = {"a": 1}

    def put(self, name: str, value: int) -> None:
        self.known[name] = value


def main() -> None:
    first, second = Registry(), Registry()
    first.put("b", 2)
    second.known["c"] = 3
    Registry.known["d"] = 4
    print(Registry.known, first.known == second.known)
    for lex in [Lexer("ab cd"), Wide("ab cd")]:
        print(lex.words(), lex.size(), lex.joined, Lexer.table[1], lex.first)
    if Lexer.token.match("a"):
        print(Wide.token.pattern, Lexer.names)


if __name__ == "__main__":
    main()
