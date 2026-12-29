import json
from typing import Annotated

from pydantic import BaseModel, Field, SecretStr, ValidationError


class Login(BaseModel):
    token: Annotated[SecretStr, Field(min_length=1)]
    pin: SecretStr | None = Field(default=None, max_length=4)
    keys: list[SecretStr] = Field(default_factory=list, max_length=1)


def main() -> None:
    texts = (
        '{"token": ""}',
        '{"token": "é", "pin": "12345"}',
        '{"token": "a", "pin": null, "keys": ["a", "b"]}',
        '{"token": 3}',
    )
    for text in texts:
        try:
            print(Login.model_validate_json(text))
        except ValidationError as e:
            print(e.errors())
            print(e)
    for pin in ("1234", "12345"):
        try:
            print(Login(token=SecretStr("t"), pin=SecretStr(pin)).model_dump_json())
        except ValidationError as e:
            print(e.error_count(), e)
    print(json.dumps(Login.model_json_schema()))


if __name__ == "__main__":
    main()
