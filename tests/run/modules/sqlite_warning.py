import sqlite3
import warnings


def main() -> None:
    try:
        raise sqlite3.Warning("one statement at a time")
    except sqlite3.Warning as e:
        print(type(e).__name__, e, repr(e))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warnings.warn("plain", stacklevel=1)
    print([str(w.message) for w in caught])


if __name__ == "__main__":
    main()
