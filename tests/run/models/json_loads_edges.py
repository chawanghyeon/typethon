import json

from pydantic import BaseModel, ValidationError


class Whole(BaseModel):
    x: int


def main() -> None:
    for text in ("", "{", '{"é": }', '"a\nb"', "-Inf", "[1,\n 2,\n é]"):
        try:
            print(json.loads(text))
        except ValueError as e:
            print(e)
    print(json.loads("NaN"), json.loads("[Infinity, -Infinity, 1.5]"))
    data = json.loads('{"NaN": "Infinity \\" NaN", "x": NaN}')
    print(data, data["x"], json.dumps(data))
    print(json.dumps([float("inf"), 1.0]))
    try:
        Whole.model_validate(data)
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
