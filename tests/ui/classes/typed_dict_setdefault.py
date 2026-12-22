from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def main() -> None:
    m: Movie = {"name": "Alien", "year": 1979}
    m.setdefault("year", 1)
    print(m)


if __name__ == "__main__":
    main()
