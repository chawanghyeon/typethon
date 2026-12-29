def found(text: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for word in text.split():
        items.append({"title": word, "state": ""})
    return items[:2]


def kept(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return rows[:1]


def mark(rows: list[dict[str, str]]) -> None:
    rows[0]["state"] = "done"


if __name__ == "__main__":
    tasks = found("a b c")
    mark(tasks)
    print(tasks, kept(tasks))
