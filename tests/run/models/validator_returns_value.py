from typing import Annotated

from pydantic import AfterValidator, BaseModel, ValidationError, field_serializer, field_validator

from typethon import own


def not_empty(value: own[list[int]]) -> list[int]:
    if len(value) == 0:
        raise ValueError("empty")
    return value


class Post(BaseModel):
    tags: list[str]
    links: dict[str, int] = {}
    notes: list[str] | None = None
    sizes: Annotated[list[int], AfterValidator(not_empty)] = [1]

    @field_validator("tags")
    @classmethod
    def few(cls, v: list[str]) -> list[str]:
        if len(v) > 2:
            raise ValueError("too many")
        return v

    @field_validator("links", mode="before")
    @classmethod
    def positive(cls, v: dict[str, int]) -> dict[str, int]:
        for key in v:
            if v[key] < 0:
                raise ValueError("negative " + key)
        return v

    @field_validator("notes")
    @classmethod
    def trimmed(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return v
        return [x.strip() for x in v] if len(v) > 1 else v

    @field_serializer("tags")
    def shown(self, v: list[str]) -> list[str]:
        return v if len(v) < 2 else [v[0], "..."]


def read(text: str) -> str:
    try:
        return repr(Post.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def make(tags: list[str], link: int) -> str:
    try:
        return repr(Post(tags=[t for t in tags], links={"a": link}, notes=[" x", "y "], sizes=[2]))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(make(["a"], 1))
    print(make(["a", "b", "c"], -1))
    print(read('{"tags": ["a", "b"], "links": {"x": 1}, "notes": ["  one "], "sizes": [3, 4]}'))
    print(read('{"tags": ["a", "b", "c"], "links": {"x": -1}, "sizes": []}'))
    print(read('{"tags": [], "notes": null}'))
    print(Post(tags=["a", "b"]).model_dump_json())
    print(Post(tags=["a"]).model_dump_json())


if __name__ == "__main__":
    main()
