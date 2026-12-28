from datetime import date

from pydantic import BaseModel


class Entry(BaseModel):
    name: str = "a"


class Visit(Entry):
    date: date | None = None


def main() -> None:
    print(Visit())


if __name__ == "__main__":
    main()
