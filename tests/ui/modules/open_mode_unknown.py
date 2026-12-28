def save(path: str, mode: str) -> None:
    with open(path, mode) as f:
        f.write("a")


def load(path: str, raw: bool) -> int:
    mode = "rb" if raw else "r"
    with open(path, mode) as f:
        return len(f.read())


def grown(path: str, more: bool) -> None:
    mode = "a"
    if more:
        mode += "+"
    with open(path, mode) as f:
        f.write("a")


def main() -> None:
    save("a.txt", "w")
    grown("a.txt", True)
    print(load("a.txt", False))


if __name__ == "__main__":
    main()
