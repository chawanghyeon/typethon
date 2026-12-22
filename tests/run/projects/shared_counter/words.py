from collections import Counter

from state import PATTERN

count = Counter(["x", "x"])


def count_words(line: str) -> int:
    found = PATTERN.findall(line)
    return len(found) + count["y"]
