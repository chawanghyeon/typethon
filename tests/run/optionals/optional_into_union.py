from dataclasses import dataclass


@dataclass
class Row:
    current: int | None
    name: str | None


def merged(row: Row) -> dict[str, str | int | None]:
    content: dict[str, str | int | None] = {"detail": "x", "current": row.current, "name": row.name}
    return content


def listed(row: Row) -> list[int | str | None]:
    found: list[int | str | None] = [row.current, row.name, "end"]
    found.append(row.current)
    return found


def first(row: Row) -> int | str | None:
    return row.current if row.current is not None else row.name


def either(row: Row, named: bool) -> int | str | None:
    if named:
        return row.name
    return row.current


def shown(value: int | str | bytes | None) -> str:
    return f"<{value}>"


def narrower(value: int | str | None) -> int | str | bytes | None:
    if value is None:
        return b"none"
    return value


def main() -> None:
    for row in [Row(3, "a"), Row(None, "b"), Row(4, None)]:
        print(merged(row), listed(row), first(row), either(row, True), either(row, False))
        print(shown(row.current), shown(row.name), narrower(first(row)), row)


if __name__ == "__main__":
    main()
