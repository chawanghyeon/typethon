import difflib
import itertools
from collections.abc import Iterator

OLD = "a\nb"
NEW: str = "a\nc"
ROWS: str = "a\nbbb\ncccc"


def numbered(lines: list[str]) -> Iterator[str]:
    try:
        for n, line in enumerate(lines, 1):
            yield f"{n} {line}"
    finally:
        print("closed", len(lines))


def longer(lines: list[str], least: int) -> Iterator[str]:
    for line in lines:
        if len(line) > least:
            yield line


def shown(text: str, twice: bool) -> Iterator[str]:
    rows = numbered(text.splitlines())
    if twice:
        rows = numbered((text + "\n" + text).split("\n"))
    yield next(rows)
    yield from rows


def first(text: str) -> str:
    rows = numbered(text.splitlines())
    for row in rows:
        return row
    return ""


def guarded(text: str) -> int:
    n = 0
    try:
        rows = longer(text.splitlines(), 0)
        for row in rows:
            n += int(row)
    except ValueError as e:
        print("bad", e)
    return n


def main() -> None:
    diff = difflib.unified_diff(OLD.splitlines(), NEW.splitlines(), "v1", "v2", lineterm="", n=0)
    print("\n".join(diff))
    print(list(shown(OLD, False)), list(shown(NEW, True)))
    print(first(OLD), first(""))
    print(guarded("1\n2\n3"), guarded("1\nx"))
    rows = longer(ROWS.splitlines(), 1)
    print(next(rows))
    print(list(rows))
    pairs = itertools.zip_longest(OLD.split(), [*NEW.split(), "d"], fillvalue="-")
    print(list(pairs))


if __name__ == "__main__":
    main()
