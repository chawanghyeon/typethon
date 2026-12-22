from typing import TypedDict


class Movie(TypedDict):
    name: str
    year: int


def main() -> None:
    m: Movie = {"name": "Alien", "year": 1979}
    key = "name"
    print(m[key])


if __name__ == "__main__":
    main()
