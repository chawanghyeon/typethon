from datetime import date

from pydantic import BaseModel


class Entry(BaseModel):
    date: date | None = None


def main() -> None:
    print(Entry())


if __name__ == "__main__":
    main()
