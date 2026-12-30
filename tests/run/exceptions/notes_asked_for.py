class Lost(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"lost {code}")
        self.code: int = code


def find(d: dict[str, int], key: str) -> int:
    try:
        return d[key]
    except KeyError as e:
        e.add_note(f"among {len(d)}")
        raise


def main() -> None:
    try:
        raise ValueError("a")
    except ValueError as e:
        print(getattr(e, "__notes__", []), hasattr(e, "__notes__"))
        for note in getattr(e, "__notes__", []):
            print(note)
        if hasattr(e, "__notes__"):
            print(e.__notes__)
        try:
            print(e.__notes__)
        except AttributeError as x:
            print(x)

    try:
        raise Lost(3)
    except Lost as e:
        print(getattr(e, "__notes__", None), e.code)
        e.add_note("seen")
        notes = getattr(e, "__notes__", [])
        notes.append("own")
        print(notes, hasattr(e, "__notes__"), not hasattr(e, "__notes__"))
    last: Exception | None = None
    try:
        find({}, "k")
    except KeyError as e:
        last = e
    if last is not None:
        print("; ".join(getattr(last, "__notes__", ["none"])), len(getattr(last, "__notes__", [])))
        if not hasattr(last, "__notes__"):
            return
        print("noted")


if __name__ == "__main__":
    main()
