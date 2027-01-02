def told(text: str) -> list[int]:
    size = len(text)
    found = [0, 0, 0]
    for at in range(size):
        if text[at] == "é":
            found[0] += 1
    for at in range(size - 1, -1, -1):
        if text[at] == "b":
            found[1] += 1
    at = text.find("é")
    while at >= 0:
        found[2] += 1
        assert text[at] == "é" and text.startswith("é", at) and text.endswith("é", 0, at + 1)
        at = text.find("é", at + 1)
    return found


def places(text: str) -> int:
    size = len(text)
    whole = list(text)
    at = 1
    wrong = 0
    for _ in range(400):
        at = (at * 7919 + 13) % size
        end = min(at + at % 50, size)
        if text[at] != whole[at] or text[at - size] != whole[at] or text[at:end] != "".join(whole[at:end]):
            wrong += 1
    return wrong


def main() -> None:
    for unit in ("ab", "éab", "ab한é", "😀b"):
        text = unit * 30000
        print(len(text), told(text), places(text), text.find("zz"), text.rfind("b"))
    for turn in range(3):
        short = ("é" + "ab" * 700)[turn:]
        print(short[900], short[1:4], short.index("b", 800), short[-1])
    grown = "é" * 700
    for turn in range(2000):
        grown += "xé"[turn % 2]
        if grown[650 + turn] not in "éx":
            print("wrong")
    print(len(grown), grown[2699], grown[700], b"abc".startswith(b"", 4), b"abc".endswith((b"b", b"q"), 0, 2))


if __name__ == "__main__":
    main()
