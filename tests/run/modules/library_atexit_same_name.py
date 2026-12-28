import atexit


def bye() -> None:
    print("top bye")


def keep(word: str) -> None:
    def bye() -> None:
        print("nested bye", word)

    atexit.register(bye)


def keep_decorated(word: str) -> None:
    @atexit.register
    def bye() -> None:
        print("decorated bye", word)


@atexit.register
def last() -> None:
    print("last")


def main() -> None:
    keep("one")
    keep_decorated("two")
    atexit.register(bye)
    atexit.register(bye)
    atexit.unregister(bye)
    atexit.unregister(last)
    print("end of main")


if __name__ == "__main__":
    main()
