import os
import tempfile


def sizes(path: str) -> int:
    with open(path, "rb") as f:
        size = len(f.read())
    with open(path) as f:
        text = f.read()
        size += len(f"{text}!")
    return size


def total(numbers: list[int], names: list[str]) -> int:
    count = 0
    for item in numbers:
        count += item
    for item in names:
        count += len(item)
        print(f"{item}!")
    for item in numbers:
        count += item
    return count


def paired(rows: dict[str, int], scores: list[tuple[int, str]]) -> str:
    out = ""
    for name, score in rows.items():
        out += name * score
    for name, score in scores:
        out += score * name
    return out


def main() -> None:
    path = os.path.join(tempfile.mkdtemp(), "a.txt")
    with open(path, "w") as out:
        out.write("abc")
    print(sizes(path), total([1, 2], ["a", "bc"]), paired({"a": 2}, [(3, "b")]))
    os.remove(path)
    os.rmdir(os.path.dirname(path))


if __name__ == "__main__":
    main()
