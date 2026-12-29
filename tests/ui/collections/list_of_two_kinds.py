def query(kind: str | None, limit: int) -> tuple[str, list[str | int]]:
    sql = "SELECT id FROM events"
    args = []
    if kind is not None:
        sql += " WHERE kind = ?"
        args.append(kind)
    args.append(limit)
    return sql + " LIMIT ?", args


def columns(names: list[str], missing: bool) -> int:
    held = []
    for name in names:
        held.append(name)
    if missing:
        held.append(None)
    return len(held)


def main() -> None:
    print(query("x", 5), query(None, 1))
    print(columns(["a"], True))


if __name__ == "__main__":
    main()
