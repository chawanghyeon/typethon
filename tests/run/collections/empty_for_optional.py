def seen(log: list[tuple[int, int]] | None = None) -> int:
    return -1 if log is None else len(log)


def known(names: dict[str, int] | None) -> int:
    return -1 if names is None else len(names)


def main() -> None:
    log = []
    names = {}
    print(seen(log), known(names), seen(), known(None))
    log.append((1, 2))
    names["a"] = 1
    print(seen(log), known(names), log, names)


if __name__ == "__main__":
    main()
