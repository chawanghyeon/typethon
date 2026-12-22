from pydantic import BaseModel, computed_field


class Box(BaseModel):
    width: int

    @computed_field(return_type=float)
    @property
    def area(self) -> int:
        return self.width

    @computed_field(kind="x")
    @property
    def other(self) -> int:
        return self.width


def main() -> None:
    print(Box(width=1))


if __name__ == "__main__":
    main()
