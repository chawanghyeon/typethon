from typing import Any

from pydantic import BaseModel, ValidationError


class Reading(BaseModel):
    values: list[int | float]
    result: int | float | dict[str, int] | None = None
    scalar: int | float | str | bool | None = None


class Real(BaseModel):
    value: float | int


def main() -> None:
    texts = [
        '{"values": [1, 1.0, 2.5, "3", "3.5", true, "1e3"]}',
        '{"values": [], "result": {"a": "1"}, "scalar": "1"}',
        '{"values": [0], "result": 2, "scalar": true}',
        '{"values": [0], "result": 2.0, "scalar": 1}',
        '{"values": ["x"], "result": "y", "scalar": []}',
    ]
    for text in texts:
        try:
            reading = Reading.model_validate_json(text)
            print(reading, reading.model_dump_json(), reading.model_dump())
        except ValidationError as error:
            print(error)
    print(Real.model_validate_json('{"value": "1"}'), Real.model_validate_json('{"value": 1}'))
    print(Reading(values=[1, 2.0], result=3.5, scalar=False))
    fields: dict[str, Any] = {"a": 1, "b": 1.5, "c": True}
    for name in fields:
        held: int | float | str | bool | None = fields[name]
        print(held, type(held).__name__)


if __name__ == "__main__":
    main()
