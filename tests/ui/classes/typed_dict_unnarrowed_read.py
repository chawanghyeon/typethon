from typing import NotRequired, TypedDict


class Movie(TypedDict):
    name: str
    note: NotRequired[str]


def main() -> None:
    m: Movie = {"name": "Alien"}
    print(m["note"])


if __name__ == "__main__":
    main()
