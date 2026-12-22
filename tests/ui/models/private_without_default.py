from pydantic import BaseModel


class Counter(BaseModel):
    name: str
    _hits: int


def main() -> None:
    print(repr(Counter(name="a")))


if __name__ == "__main__":
    main()
