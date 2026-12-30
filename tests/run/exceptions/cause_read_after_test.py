class Bad(Exception):
    pass


def run(kind: str) -> None:
    try:
        int(kind)
    except ValueError as e:
        if kind == "x":
            raise Bad("no") from e
        raise Bad("yes") from None


def main() -> None:
    for kind in "xy":
        try:
            run(kind)
        except Bad as e:
            if e.__cause__ is not None:
                print(e.__cause__.args, hasattr(e.__cause__, "__notes__"))
                for a in e.__cause__.args:
                    print(a)
            print(e, e.__context__ is not None and len(e.__context__.args) > 0)


if __name__ == "__main__":
    main()
