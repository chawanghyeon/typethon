class DsnError(Exception):
    pass


def kept(last: DsnError | None) -> str:
    given: BaseException | None = last if last is not None else None
    return repr(given)


def handed(last: DsnError | None) -> str:
    return shown(last)


def shown(e: BaseException | None) -> str:
    return repr(e)


def from_it(last: DsnError | None) -> None:
    raise ValueError("x") from (last if last is not None else None)


def main() -> None:
    print(kept(None), kept(DsnError("a")))
    print(handed(None), handed(DsnError("a")))
    last: DsnError | None = DsnError("twice")
    print(shown(last), shown(last), last)
    try:
        from_it(last)
    except ValueError as e:
        print(repr(e.__cause__), last)
    whole: Exception | None = last
    print(repr(whole))


if __name__ == "__main__":
    main()
