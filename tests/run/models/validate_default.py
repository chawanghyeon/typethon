from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Level(BaseModel):
    model_config = ConfigDict(validate_default=True)

    name: str = "base"
    level: int = Field(default=5, le=3)


def main() -> None:
    try:
        Level()
    except ValidationError as error:
        print(error)
    try:
        Level.model_validate_json('{"name": "x"}')
    except ValidationError as error:
        print(error)
    print(repr(Level(level=2)))
    print(repr(Level.model_validate_json('{"level": 1}')))


if __name__ == "__main__":
    main()
