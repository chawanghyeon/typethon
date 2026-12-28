import typing
from typing import Dict, List, Optional


def longest(words: "List[str]") -> "Optional[str]":
    best: "Optional[str]" = None
    for word in words:
        if best is None or len(word) > len(best):
            best = word
    return best


def counted(words: List[str]) -> "Dict[str, Dict[str, int]]":
    found: Dict[str, Dict[str, int]] = {}
    for word in words:
        found[word] = {word: len(word)}
    return found


def pairs(count: int) -> "list[typing.Tuple[int, int]]":
    return [(n, n) for n in range(count)]


def main() -> None:
    words = ["to", "be", "or", "not"]
    print(longest(words), longest([]))
    print(counted(words), pairs(2))


if __name__ == "__main__":
    main()
