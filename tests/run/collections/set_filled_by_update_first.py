def parts(text: str) -> list[str]:
    return text.split(",")


def first(names: list[str | None]) -> list[str]:
    found = []
    for name in names:
        if name is not None and name != "x":
            found.append(name)
    return found


def main() -> None:
    seen = set()
    for text in ["a,b", "b,c"]:
        print(len(seen))
        seen.update(parts(text))
    print(sorted(seen), first(["a", None, "x", "b"]))


if __name__ == "__main__":
    main()
