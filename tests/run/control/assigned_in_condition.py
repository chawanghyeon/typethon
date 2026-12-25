import re


class Loud:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        print("drop", self.name)

    def words(self) -> list[str]:
        return self.name.split()


def clock(value: str) -> int:
    if len(value) > 2 and (match := re.fullmatch(r"(\d+):(\d+)", value.strip())):
        minutes, remainder = map(int, match.groups())
        return minutes * 60 + remainder
    return -1


def pair(value: str) -> int:
    if len(value) <= 2 or not (parts := value.split(":")):
        return 0
    a, b = map(int, parts)
    return a * 60 + b


def either(value: str) -> str:
    if value and (value[0] == "a" or (first := value.split()[0]) == "b" or len(first) > 3):
        return "in " + value.upper()
    return "out"


def nested(value: str, on: bool) -> list[str]:
    if on and not (value == "" or (parts := Loud(value).words()) == [] or parts[0] == "x"):
        parts.append("end")
        return parts
    return []


def chosen(value: str) -> str:
    return words[0] + "!" if len(value) > 1 and (words := Loud(value).words()) else value + "?"


def drained(lines: list[str]) -> list[str]:
    found: list[str] = []
    i = 0
    while i < len(lines) and (parts := lines[i].split(",")) and (word := parts[0].strip()) != "stop":
        i += 1
        if len(word) > 3 and (kept := word[:3]):
            found.append(kept)
            continue
        parts.append(word)
        found += parts
    found.append("done")
    return found


def owned(on: bool) -> int:
    if on and (held := Loud("held")).name == "held":
        print("in", held.name)
    else:
        print("missed")
    return 1


def main() -> None:
    print(clock("4:10"), clock("x"), clock("abc"))
    print(pair("4:10"), pair("4"))
    print(either("a b"), either("b"), either("long word"), either("cat"), either(""))
    print(nested("p q", True), nested("x y", True), nested("", True), nested("p", False))
    print(chosen("a b"), chosen("c"))
    print(drained(["a,b", "word,c", "stop", "z"]), drained([]))
    print(owned(True), owned(False))


if __name__ == "__main__":
    main()
