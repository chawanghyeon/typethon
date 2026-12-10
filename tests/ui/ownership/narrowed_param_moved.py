def keep(v: list[int] | None) -> list[int]:
    if v is not None:
        return v
    return []


def pick(v: int | list[int]) -> list[int]:
    if isinstance(v, list):
        return v
    return []


def main() -> None:
    print(keep([1]), pick([2]), pick(3))


if __name__ == "__main__":
    main()
