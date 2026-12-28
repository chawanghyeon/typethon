def shown(value: str | int | None) -> str:
    return "nothing" if value is None else f"<{value}>"


def cached(texts: list[str]) -> list[str]:
    held: str | None = None
    out: list[str] = []

    def fill(text: str) -> bool:
        nonlocal held
        held = text * 12 if text != "" else None
        return held is not None

    for text in texts:
        if held is None and fill(text):
            out.append(shown(held))
        elif held is None:
            out.append("still " + shown(held))
        else:
            out.append(f"had {len(held)}")
            held = None
    return out


def looped(texts: list[str]) -> list[str]:
    held: str | None = None
    out: list[str] = []

    def fill(text: str) -> None:
        nonlocal held
        held = text * 3 if text != "" else None

    if held is None:
        for text in texts:
            out.append(shown(held))
            fill(text)
    out.append(shown(held))
    return out


def main() -> None:
    print(cached(["a", "b", "", "c"]))
    print(cached([]))
    print(looped(["a", "", "b"]))


if __name__ == "__main__":
    main()
