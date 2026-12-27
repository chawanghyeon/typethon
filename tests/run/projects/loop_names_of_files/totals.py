total = 0
words: list[str] = []
for size in [1, 2, 3]:
    total += size
for word in ["a", "b"]:
    words.append(word.upper())
try:
    words.append(str(int("x")))
except ValueError as problem:
    words.append(type(problem).__name__)


def value() -> str:
    return f"{total} {words}"
