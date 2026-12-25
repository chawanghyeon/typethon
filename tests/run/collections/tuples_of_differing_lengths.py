from typing import Any

FOLDERS = {
    ("invoice", "receipt"): "_receipts",
    ("contract",): "_contracts",
    ("a", "b", "c"): "_letters",
}


def folder(name: str) -> str | None:
    for words, place in FOLDERS.items():
        if any(word in name for word in words):
            return place
    return None


def main() -> None:
    print(folder("my contract.pdf"), folder("invoice"), folder("xyz"))
    print(FOLDERS[("contract",)], ("a", "b") in FOLDERS)
    names = {("a",), ("b", "c", "d")}
    print(("a",) in names, len(names))
    steps = [(1,), (1, 2), (1, 2, 3)]
    print([sum(step) for step in steps], steps)
    counts: dict[str, int] = {"a": 1}
    counts.update(b=2, c=3)
    counts.update({"a": 4}, e=5)
    read: Any = {"k": 1}
    read.update(z=[1, 2])
    read.update({"y": None}, k=2)
    print(counts, read)


if __name__ == "__main__":
    main()
