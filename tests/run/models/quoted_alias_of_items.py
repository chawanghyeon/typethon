from typing import Annotated

from pydantic import BaseModel, Field, ValidationError

Small = Annotated[int, Field(gt=3)]


class Row(BaseModel):
    sizes: list["Small"]
    one: "Small | None" = None


class Late(BaseModel):
    sizes: list["Big"]


Big = Annotated[int, Field(gt=3)]
Late.model_rebuild()


def main() -> None:
    for text in ('{"sizes": [1]}', '{"sizes": [5], "one": 2}'):
        try:
            print(Row.model_validate_json(text))
        except ValidationError as e:
            print(e)
    try:
        print(Late.model_validate_json('{"sizes": [1]}'))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
