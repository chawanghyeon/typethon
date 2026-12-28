def told(n: int, name: str, rate: float) -> str:
    here = n in (None,)
    gone = name not in [None, None]
    if rate in (None,):
        return "no rate"
    return f"{here} {gone}"


def kept(values: list[int]) -> list[int]:
    return [v for v in values if v not in (None,)]


def among(part: str | None) -> bool:
    return None in (None, part)


def main() -> None:
    print(told(3, "a", 0.5), kept([1, 0, 2]), among("a"), among(None))


if __name__ == "__main__":
    main()
