from dataclasses import dataclass


@dataclass
class Entry:
    name: str | None
    tags: list[str | None]


def shown(text: str) -> str:
    return f"<{text}>"


def lengths(rows: list[dict[str, str | None]]) -> list[int]:
    return [len(row["name"] or "none") for row in rows]


def main() -> None:
    values: dict[str, str | None] = {"MULTI": "one\ntwo", "EMPTY": "", "NONE": None}
    print((values["MULTI"] or "").splitlines(), (values["NONE"] or "x").upper())
    print(shown(values["NONE"] or "default"), shown(values["EMPTY"] or "empty"))
    print((values["MULTI"] or "") + "!", f"{values['NONE'] or 'nothing'}")
    entries = [Entry(None, ["a", None]), Entry("b", [None])]
    for entry in entries:
        print(entry.name or "?", entry.tags[0] or "no tag", entries[1].tags[0] or entry.name or "both")
    numbers: list[int | None] = [None, 0, 3]
    print([(numbers[k] or 7) + 1 for k in range(3)])
    print(lengths([{"name": None}, {"name": "ab"}, {"name": ""}]))
    kept: str = values["NONE"] or values["EMPTY"] or "last"
    print(kept, values)


if __name__ == "__main__":
    main()
