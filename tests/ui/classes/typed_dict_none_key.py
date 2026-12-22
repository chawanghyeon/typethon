from typing import NotRequired, TypedDict


class Movie(TypedDict):
    name: str
    note: NotRequired[str | None]


def main() -> None:
    m: Movie = {"name": "Alien"}
    print(m)


if __name__ == "__main__":
    main()
