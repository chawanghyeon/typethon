from pydantic import BaseModel, PositiveInt


class Cart(BaseModel):
    counts: list[PositiveInt]


def main() -> None:
    print(repr(Cart(counts=[1])))


if __name__ == "__main__":
    main()
