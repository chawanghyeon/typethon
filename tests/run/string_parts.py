from dataclasses import dataclass


@dataclass
class Doc:
    title: str
    lines: list[str]


def initials(text: str) -> str:
    out = ""
    for w in text.split():
        out += w[0]
    return out


def reverse(s: str) -> str:
    out = ""
    for c in s:
        out = c + out
    return out


def count_vowels(s: str) -> int:
    n = 0
    for c in s:
        if c == "a" or c == "e" or c == "i" or c == "o" or c == "u":
            n += 1
    return n


def main() -> None:
    s = "héllo wörld"
    print(s[0], s[1], s[-1], s[4] + s[6])
    print(s[2:5], s[:5], s[6:], s[-5:], s[:-6], s[3:3], s[8:2], s[-100:100])
    print(len(s[1:]), s[1:][0])
    print(reverse(s), count_vowels("education"))
    for c in "ab€":
        print(c, len(c))
    text = "  the quick\tbrown\n fox  "
    words = text.split()
    print(words, initials(text))
    print("a,,b,".split(","), "".split(","), "".split(), "x".split("x"), "a--b--c".split("--"))
    print("-".join(words), "".join(["x", "y"]), ", ".join([]), "+".join(["solo"]))
    print("[" + "  pad \n".strip() + "]", "[" + "  pad ".lstrip() + "]", "[" + "  pad ".rstrip() + "]")
    print("xxhixyx".strip("xy"), "\u3000wide\u00a0".strip(), "..a..".lstrip("."), "..a..".rstrip("."))
    doc = Doc("Report", ["first line", "second"])
    print(doc.title[0:3], doc.lines[1][0], doc.lines[0].split()[1])
    head = doc.title[:2]
    head += "!"
    print(head, doc.title)
    total = 0
    for word in "one two three".split():
        total += len(word)
    print(total)


if __name__ == "__main__":
    main()
