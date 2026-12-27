from pydantic import BaseModel, Field, TypeAdapter, ValidationError


class Row(BaseModel):
    sizes: dict[str, int]
    total: int = Field(default=0, alias="sum.total")


class Table(BaseModel):
    rows: dict[str, Row]


SIZES = TypeAdapter(dict[str, list[int]])


def main() -> None:
    texts = (
        '{"sizes": {"a.b": 1}, "sum.total": 4}',
        '{"sizes": {"plain": "x"}}',
        '{"sizes": {"a.b": "x", "": "y", ".": "z"}}',
        '{"sizes": {}, "sum.total": "z"}',
    )
    for text in texts:
        try:
            print(repr(Row.model_validate_json(text)))
        except ValidationError as e:
            print(e)
            print([error["loc"] for error in e.errors()])
    try:
        Table.model_validate({"rows": {"v1.2": {"sizes": {"a.b": 1.5}}}})
    except ValidationError as e:
        print(e)
    try:
        SIZES.validate_json('{"a.b": [1, "x"]}')
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
