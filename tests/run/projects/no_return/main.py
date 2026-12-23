import errors
from errors import stop


def load(name: str | None) -> int:
    if name is None:
        stop("no name")
    if name == "":
        errors.stop("empty name")
    return len(name)


def kind(n: int) -> str:
    if n > 0:
        return "above"
    stop("not above zero")


def main() -> None:
    print(load("ab"), kind(1))
    names: list[str | None] = [None, ""]
    for name in names:
        try:
            print(load(name))
        except errors.Stopped as e:
            print("stopped:", e)
    try:
        print(kind(0))
    except errors.Stopped as e:
        print("stopped:", e)


if __name__ == "__main__":
    main()
