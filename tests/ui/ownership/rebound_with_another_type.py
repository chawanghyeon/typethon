def size(text: str) -> int:
    text = text.split(",")
    return len(text)


def total(lines: list[str]) -> int:
    count = 0
    for line in lines:
        line = line.strip()
        line = line.split(" ")
        line = [int(p) for p in line]
        count += sum(line)
    return count


def ordered(names: set[str]) -> str:
    names = sorted(names)
    return ", ".join(names)


def table(rows: list[str]) -> str:
    rows = [r.split("=") for r in rows]
    rows = {k: int(v) for k, v in rows}
    return f"{rows} has {len(rows)} rows"


def twice(rows: list[str]) -> None:
    rows = [len(r) for r in rows]
    print(rows)


def main() -> None:
    n = "12"
    n = int(n)
    print(n + 1, size("a,b"), total(["1 2 ", "3"]), ordered({"b", "a"}), table(["a=1"]))
    twice(["ab"])
    d = {}
    d["a"] = 1
    d = list(d.items())
    print(d)


if __name__ == "__main__":
    main()
