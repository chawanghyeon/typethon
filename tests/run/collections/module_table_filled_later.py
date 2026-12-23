items: dict[str, dict[str, str]] = {}
names: list[str] = []
seen: set[int] = set()


def load() -> None:
    items["foo"] = {"name": "Fighters"}
    items["bar"] = {"name": "Tenders"}
    names.append("foo")
    seen.add(3)


def read(key: str) -> str:
    return items[key]["name"]


def main() -> None:
    load()
    print(read("foo"), read("bar"))
    print(names, seen)
    items["baz"] = {"name": "Other"}
    names.append("baz")
    print(len(items), names)


if __name__ == "__main__":
    main()
