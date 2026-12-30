def find(d: dict[str, int], key: str) -> int:
    try:
        return d[key]
    except KeyError as e:
        e.add_note(f"among {len(d)}")
        raise


def last_of(found: list[Exception]) -> Exception:
    return ValueError(str(len(found)))


def main() -> None:
    try:
        find({}, "k")
    except KeyError as e:
        for note in getattr(e, "__notes__", ()):
            print(note)
    print(hasattr(last_of([]), "__notes__"))


if __name__ == "__main__":
    main()
