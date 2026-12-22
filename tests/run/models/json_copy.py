from pydantic import BaseModel, Field


class Point(BaseModel):
    x: int
    y: int
    label: str | None = None
    full_name: str = Field(default="p", serialization_alias="fullName")


def main() -> None:
    p = Point(x=1, y=2)
    print(p.model_dump_json())
    print(p.model_dump_json(exclude_none=True, by_alias=True))
    q = p.model_copy(update={"x": 5})
    print(repr(q), repr(p))
    r = Point.model_validate_json('{"x": 3, "y": 4, "label": "z"}')
    print(repr(r))


if __name__ == "__main__":
    main()
