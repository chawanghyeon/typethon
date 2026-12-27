def convert(text: str) -> int:
    try:
        return int(text)
    except ValueError as e:
        e.add_note(f"while reading {text}")
        e.add_note("again")
        raise RuntimeError("no number")  # noqa: B904


def late() -> None:
    try:
        raise ValueError("first")
    except ValueError as e:
        try:
            raise KeyError("second")
        except KeyError as k:
            e.add_note("late")
            context = k.__context__
            if context is not None:
                print(repr(context), context.__notes__)
        print(e.__notes__)


def main() -> None:
    try:
        convert("x")
    except RuntimeError as e:
        context = e.__context__
        if context is not None:
            print(type(context).__name__, context)
            print(context.__notes__)
    late()


if __name__ == "__main__":
    main()
