from pydantic import BaseModel, ValidationError, computed_field, field_serializer, model_validator


class Sized(BaseModel):
    size: int = 1

    @model_validator(mode="after")
    def together(self) -> "Sized":
        if self.size == 13:
            raise ValueError("thirteen")
        return self

    @computed_field(repr=False)
    @property
    def area(self) -> int:
        return self.size * self.size

    @field_serializer("size")
    def written(self, size: int) -> str:
        return f"{size} cm"


class Deep(Sized):
    depth: int = 1


def main() -> None:
    for text in ('{"size": 3}', '{"size": 13, "depth": 2}'):
        try:
            print(Deep.model_validate_json(text).model_dump_json())
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
