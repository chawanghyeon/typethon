rows: dict[str, list[int]] = {"a": [1, 2]}


def upsert(key: str, value: int) -> None:
    global rows
    if key in rows:
        row = rows[key]
        row.append(value)
        print("changed", row)
    else:
        row = [value]
        print("new", row)
        rows[key] = row


def describe(count: int) -> str:
    if count > 1:
        label = "many"
        print(label, count * 2)
    elif count == 1:
        label = 1
        print(label + 1)
    else:
        label = [count]
        print(label)
    return "done"


def main() -> None:
    upsert("a", 3)
    upsert("b", 4)
    upsert("b", 5)
    print(rows)
    print(describe(3), describe(1), describe(0))


if __name__ == "__main__":
    main()
