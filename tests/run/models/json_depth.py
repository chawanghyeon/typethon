import json
from typing import Any

from pydantic import BaseModel, ValidationError


class Whole(BaseModel):
    x: int


class Held(BaseModel):
    data: dict[str, Any]


def nested(depth: int) -> str:
    return "[" * depth + "]" * depth


def main() -> None:
    data = json.loads(nested(300))
    print(len(data), data == json.loads(nested(300)), data == json.loads(nested(299)))
    kept = json.loads('{"a": ' + nested(700) + "}")
    print(len(kept["a"]), len(json.dumps(kept)))
    held = Held.model_validate(json.loads('{"data": {"deep": ' + nested(400) + "}}"))
    print(len(held.data["deep"]))
    for depth in (150, 199):
        try:
            Whole.model_validate_json('{"x": ' + nested(depth) + "}")
        except ValidationError:
            print("rejected", depth)
    try:
        Whole.model_validate(json.loads('{"x": ' + nested(700) + "}"))
    except ValidationError:
        print("rejected 700")
    try:
        json.loads(nested(3000000))
    except RecursionError:
        print("too deep")


if __name__ == "__main__":
    main()
