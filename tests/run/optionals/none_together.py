def pages(last: int) -> int:
    page, end = 0, None
    while end is None or page < end:
        page += 1
        end = last
    return page


def build(kind: str) -> str | None:
    if kind == "new":
        made = "built"
    else:
        made = None
    return made


def main() -> None:
    first = second = None
    for word in ("a", "bb"):
        if first is None:
            first = word
        else:
            second = len(word)
    print(first, second)
    print(pages(3), build("new"), build("old"))
    failed: list[str] = []
    for code in (0, 1):
        (failed.append(f"code {code}") if code else None)
    print(failed)


if __name__ == "__main__":
    main()
