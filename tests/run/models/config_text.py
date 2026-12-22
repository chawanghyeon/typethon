from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Tag(BaseModel):
    model_config = ConfigDict(str_to_lower=True, str_strip_whitespace=True, str_min_length=2, str_max_length=8)

    name: str
    note: str | None = None
    code: str = Field(default="ab", max_length=3)
    count: int = 0


class Shout(BaseModel):
    model_config = ConfigDict(str_to_upper=True)

    word: str


def main() -> None:
    print(repr(Tag(name="  ABc ")))
    print(repr(Tag(name="xy", note="HeLLo", count=3)))
    print(repr(Tag.model_validate_json('{"name": "  QRS ", "note": "Mixed"}')))
    print(repr(Shout(word="quiet")))
    for text in ("A", "abcdefghij", "  Z  "):
        try:
            print(Tag(name=text))
        except ValidationError as error:
            print(error)
    try:
        Tag.model_validate_json('{"name": "A", "code": "toolong"}')
    except ValidationError as error:
        print(error)
    try:
        Tag(name="ok", code="abcd")
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()
