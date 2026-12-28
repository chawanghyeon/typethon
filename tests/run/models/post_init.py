from typing import Any, Self

from pydantic import BaseModel, ValidationError, field_validator, model_validator

from typethon import inout


class Page(BaseModel):
    title: str
    slug: str = ""

    @field_validator("title")
    @classmethod
    def clean(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def short(self) -> "Page":
        if len(self.slug) > 12:
            raise ValueError("long slug " + self.slug)
        return self

    def model_post_init(self: inout[Self], context: Any) -> None:
        if self.title == "none":
            raise ValueError("no title")
        if self.slug == "":
            self.slug = self.title.lower().replace(" ", "-")


class Book(Page):
    pages: int = 1


class Chapter(Page):
    number: int = 1

    def model_post_init(self: inout[Self], context: Any) -> None:
        super().model_post_init(context)
        self.slug = f"{self.slug}-{self.number}"


def main() -> None:
    print(repr(Page(title=" My Page ")), repr(Page(title="A", slug="given")))
    print(repr(Page.model_validate_json('{"title": "From Text"}')))
    print(Book(title="Big Book", pages=3).model_dump_json())
    print(repr(Chapter(title="Start")), repr(Chapter.model_validate({"title": "End", "number": 9})))
    print(repr(Page.model_construct(title="Raw Text")))
    for title in ("none", "One very long title"):
        try:
            print(repr(Page(title=title)))
        except ValidationError as e:
            print(e)
        try:
            print(repr(Book.model_validate({"title": title})))
        except ValidationError as e:
            print(e)


if __name__ == "__main__":
    main()
