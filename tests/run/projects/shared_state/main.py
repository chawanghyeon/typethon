import errors
import store
from store import add, shown, tag


def main() -> None:
    first = add("one")
    second = add("two")
    tag(first, "x")
    tag(second, "y")
    tag(second, "z")
    print(shown(), store.counter, len(store.log))
    try:
        tag(9, "w")
    except errors.Missing as e:
        print("missing", e, e.code, e.key)
    except errors.StoreError as e:
        print("other", e.detail)
    print(len(store.entries), store.log)


if __name__ == "__main__":
    main()
