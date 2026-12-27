def first() -> str:
    print("first")
    return "a"


def rest() -> list[str]:
    print("rest")
    return ["b", "c"]


def between(text: str) -> str:
    print("sep")
    return text


def main() -> None:
    print(first(), *rest(), sep=between("-"))
    print(*rest(), sep=between(""), end=first() + "\n")
    mark = "+"
    print(*rest(), 4, *[5, 6], sep=mark)
    nothing: list[int] = []
    print(*nothing, sep=between("/"))


if __name__ == "__main__":
    main()
