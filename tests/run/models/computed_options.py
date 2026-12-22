from pydantic import BaseModel, Field, computed_field


class Box(BaseModel):
    width: int
    height: int
    unit: str = Field(default="cm", init=False)

    @computed_field(alias="boxArea", repr=False)
    @property
    def area(self) -> int:
        return self.width * self.height

    @computed_field(return_type=str)
    @property
    def size(self) -> str:
        return f"{self.width}x{self.height}"

    @computed_field(title="Perimeter text", description="all four sides")
    @property
    def around(self) -> int:
        return 2 * (self.width + self.height)


def main() -> None:
    box = Box(width=2, height=3)
    print(repr(box))
    print(box)
    print(box.model_dump_json())
    print(box.model_dump_json(by_alias=True))
    print(box.model_dump_json(exclude_computed_fields=True))
    print(box.model_dump_json(round_trip=True))
    print(box.area, box.size, box.around)
    print(Box.model_json_schema(mode="serialization"))


if __name__ == "__main__":
    main()
