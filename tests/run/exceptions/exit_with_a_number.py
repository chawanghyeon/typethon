class Plain(SystemExit):
    pass


def leave(kind: int) -> None:
    if kind == 0:
        raise SystemExit(3)
    if kind == 1:
        raise Plain(kind + 3)
    stored = SystemExit(kind)
    print(repr(stored), stored)
    raise stored


def main() -> None:
    for kind in range(3):
        try:
            leave(kind)
        except SystemExit as e:
            print(repr(e), e, e.code, e.code == kind)
    err = SystemExit(0)
    raise err


if __name__ == "__main__":
    main()
