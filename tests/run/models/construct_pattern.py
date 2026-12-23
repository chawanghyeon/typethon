from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, ValidationError, constr


class Item(BaseModel):
    id: int
    text: str = Field(min_length=2, max_length=8, pattern=r"^\w+$")
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")
    code: str | None = Field(default=None, pattern=r"^\d{3}$")


class Slug(BaseModel):
    slug: constr(strip_whitespace=True, pattern="^[a-z-]+$")  # type: ignore
    tag: Annotated[str, StringConstraints(pattern=r"^#")]


class Draft(BaseModel):
    title: str = Field(default="", pattern="^[A-Z]")
    owner: EmailStr = Field(default="a@example.com", pattern="example.com$")


class Assigned(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    sku: str = Field(alias="itemSku", pattern="^[A-Z]{3}$")


class Child(Item):
    extra: str = Field(pattern="^x")


def make(text: str, priority: str, code: str | None) -> str:
    try:
        return repr(Item(id=1, text=text, priority=priority, code=code))
    except ValidationError as e:
        return str(e)


def slugged(slug: str, tag: str) -> str:
    try:
        return repr(Slug(slug=slug, tag=tag))
    except ValidationError as e:
        return str(e)


def drafted(title: str, owner: str) -> str:
    try:
        return repr(Draft(title=title, owner=owner))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(make("milk", "high", "123"))
    print(make("milk", "urgent", None))
    print(make("a b", "", "12x"))
    print(make("a", "low", "\u0661\u0662\u0663"))
    print(make("\u00fcber", "low", None))
    print(make("much too long", "low", "1"))
    print(slugged("  my-slug ", "#a"))
    print(slugged("  My Slug ", "a"))
    print(repr(Draft()))
    print(drafted("Title", "Bob@example.com"))
    print(drafted("title", "bob@other.org"))
    print(drafted("Title", "nobody"))
    item = Item.model_construct(id=1, text="a b", priority="none", code=None)
    print(repr(item))
    print(repr(Item(id=1, text="milk").model_copy(update={"priority": "none"})))
    held = Assigned(itemSku="ABC")
    try:
        held.sku = "abc"
    except ValidationError as e:
        print(e)
    held.sku = "XYZ"
    print(repr(held))
    try:
        Assigned(itemSku="abc")
    except ValidationError as e:
        print(e)
    try:
        Child(id=2, text="ok", priority="no", extra="y")
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
