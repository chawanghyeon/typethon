from typing import Annotated

from pydantic import BaseModel, InstanceOf, PlainSerializer, SkipValidation, WrapSerializer, WrapValidator


class One(BaseModel):
    name: Annotated[str, SkipValidation]


class Two(BaseModel):
    name: Annotated[str, WrapSerializer(lambda value, handler: handler(value))]


class Three(BaseModel):
    name: Annotated[str, WrapValidator(lambda value, handler: handler(value))]


class Four(BaseModel):
    name: InstanceOf[str]


def main() -> None:
    print(One(name="a"), Two(name="b"), Three(name="c"), Four(name="d"))


if __name__ == "__main__":
    main()
