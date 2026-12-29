from typing import Any

from pydantic import BaseModel, Field, SecretStr, field_serializer


class Secret(BaseModel):
    token: SecretStr


class Partly(BaseModel):
    hidden: int = Field(default=1, exclude=True)
    size: int = 2


class Shown(BaseModel):
    size: int = 2

    @field_serializer("size")
    def show(self, v: int) -> str:
        return f"{v}0"


class Plain(BaseModel):
    size: int = 2


class Held(BaseModel):
    secret: Secret | None = None
    partly: Partly | None = None
    shown: Shown | None = None
    plain: Plain | None = None


def read(given: dict[str, Any]) -> str:
    try:
        return Held.model_validate(given).model_dump_json()
    except TypeError as e:
        return str(e)


def main() -> None:
    print(read({"secret": {"token": "abc"}, "partly": {"size": 5}, "shown": {"size": 7}}))
    print(read({"plain": Plain(size=4)}))
    print(read({"secret": Secret(token=SecretStr("abc"))}))
    print(read({"partly": Partly(hidden=9)}))
    print(read({"shown": Shown(size=3)}))
    print(Held(secret=Secret(token=SecretStr("abc")), partly=Partly(hidden=9)))


if __name__ == "__main__":
    main()
