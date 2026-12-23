from pydantic import BaseModel, Field


class Item(BaseModel):
    count: int = Field(pattern="^1")


def main() -> None:
    print(Item(count=1))


if __name__ == "__main__":
    main()
