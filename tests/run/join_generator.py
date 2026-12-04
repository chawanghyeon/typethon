from dataclasses import dataclass


@dataclass
class Item:
    name: str
    tags: list[str]


def main() -> None:
    items = [Item("apple", ["red", "sweet"]), Item("", []), Item("pear", ["green"])]
    print(", ".join(i.name for i in items))
    print("|".join(i.name for i in items if i.name))
    print("-".join(t for i in items for t in i.tags))
    print("".join(i.name for i in items if len(i.name) > 10) == "")
    print(" ".join(str(n * n) for n in range(12)))
    long = "ab".join(str(n) for n in range(3000))
    print(len(long), long[:20], long[-20:])
    items.append(Item("plum", []))
    print(len(items))


if __name__ == "__main__":
    main()
