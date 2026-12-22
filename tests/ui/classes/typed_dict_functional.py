from typing import TypedDict

Movie = TypedDict("Movie", {"name": str, "year": int})


def main() -> None:
    m: Movie = {"name": "Alien", "year": 1979}
    print(m)


if __name__ == "__main__":
    main()
