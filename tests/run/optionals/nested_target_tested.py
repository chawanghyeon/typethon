from dataclasses import dataclass


@dataclass
class Place:
    name: str


def raised(pairs: list[tuple[str, int | None]]) -> list[str]:
    return [f"{i}:{name}={value + 1}" for i, (name, value) in enumerate(pairs) if value is not None]


def by_name(pairs: list[tuple[str, int | None]], scale: list[int]) -> dict[str, int]:
    return {name: value * by for (name, value), by in zip(pairs, scale, strict=True) if value is not None}


def filled(pairs: list[tuple[str, int | None]]) -> list[int]:
    return [i * 10 + (value if value is not None else -1) for i, (_, value) in enumerate(pairs)]


def texts(pairs: list[tuple[str, int | str]]) -> list[str]:
    return [part.upper() for _, (_, part) in enumerate(pairs) if isinstance(part, str)]


def total(pairs: list[tuple[str, int | None]]) -> int:
    return sum(value * i for i, (_, value) in enumerate(pairs, 1) if value)


def names(places: list[tuple[int, Place | None]]) -> list[str]:
    return [f"{i}{place.name}" for i, (_, place) in enumerate(places) if place]


def deep(rows: list[tuple[int, tuple[str, str | None]]]) -> list[str]:
    return [key + text for _, (_, (key, text)) in enumerate(rows) if text is not None and len(text) > 1]


def main() -> None:
    pairs: list[tuple[str, int | None]] = [("a", 4), ("b", None), ("c", 0), ("d", 7)]
    print(raised(pairs))
    print(by_name(pairs, [1, 2, 3, 4]))
    print(filled(pairs))
    mixed: list[tuple[str, int | str]] = [("x", 1), ("y", "two"), ("z", "drei")]
    print(texts(mixed))
    print(total(pairs))
    print(names([(1, Place("here")), (2, None), (3, Place("there"))]))
    print(deep([(1, ("k", "long")), (2, ("m", None)), (3, ("n", "s"))]))


if __name__ == "__main__":
    main()
