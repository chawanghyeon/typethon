import re


class Rule:
    def __init__(self, find: str, replace: str, flags: int = 0) -> None:
        self.pattern: re.Pattern = re.compile(find, flags)
        self.replace: str = replace

    def applied(self, name: str) -> str:
        return self.pattern.sub(self.replace, name)


def rules(lines: list[str]) -> list[Rule]:
    made: list[Rule] = []
    for line in lines:
        find, _, replace = line.partition(" => ")
        try:
            made.append(Rule(find, replace, re.IGNORECASE))
        except re.error as e:
            print("skipped", find, "|", e, "|", e.msg, e.pos, (e.pattern or "") == find)
    return made


def whole_word(word: str, text: str) -> int:
    return len(re.findall(rf"\b{re.escape(word)}\b", text))


def shouted(m: re.Match[str]) -> str:
    return m.group().upper() + "!"


def changed(pattern: str, replace: str, text: str) -> str:
    try:
        return re.sub(pattern, replace, text)
    except re.error as e:
        return f"re.error: {e}"
    except IndexError as e:
        return f"IndexError: {e}"


def filled(replace: str, text: str) -> str:
    try:
        return re.sub(r"(?P<n>b+)", replace, text)
    except (re.error, IndexError) as e:
        return f"refused: {e}"


def late(text: str) -> str:
    return text


def main() -> None:
    names = ["IMG_0012.JPG", "img_7.jpeg", "notes (final) v2.txt", "a.b.c", "héllo wörld.md"]
    lines = [
        r"^img_(\d+)\.jpe?g$ => photo-\1.jpg",
        r"\s*\((?P<tag>\w+)\) => -\g<tag>",
        r"(unclosed => x",
        r"[z-a] => x",
        r"\s+ => _",
        r"a{3,2} => x",
    ]
    made = rules(lines)
    for name in names:
        renamed = name
        for rule in made:
            renamed = rule.applied(renamed)
        print(name, "->", renamed)
    print(whole_word("a.b", "a.b axb a.b."), whole_word("c++", "c++ x"), whole_word("wörld", "wörld wörlds"))
    print(re.sub(late("[aeiou]+"), shouted, "queue up"), re.subn(late("[aeiou]+"), "<>", "queue up", count=1))
    print(re.compile(late("(a)(b)?")).sub(lambda m: str(m.group(2)), "abaab"))
    templates = [r"\1", r"[\g<0>]", r"\2", r"\g<n>", r"\g<x>", r"\g<1", r"\q", "\\", r"\n\t\\", r"\101\0", r"\777"]
    for template in [*templates, r"\g<>", r"\g", r"\g<1a>", r"\g<007>", r"\g<1>0\60", r"a\.b", r"\g<n>\q"]:
        print(template, "|", repr(filled(template, "abbc")), repr(changed(r"(?P<n>b+)", template, "abbc")))


if __name__ == "__main__":
    main()
