from pydantic import BaseModel, Field, PrivateAttr, model_validator


class Inner(BaseModel):
    size: int = 1
    share: float = 2.0
    hidden: int = Field(default=0, exclude=True)


class Middle(BaseModel):
    inner: Inner = Inner()
    wide: Inner = Inner(size=5)
    name: str = "m"

    @model_validator(mode="after")
    def named(self) -> "Middle":
        if self.name == "":
            raise ValueError("no name")
        return self


class Outer(BaseModel):
    middle: Middle = Field(default_factory=Middle)
    many: list[Inner] = Field(default_factory=lambda: [Inner(), Inner(share=3)])
    maybe: Inner | None = Inner(hidden=4)
    _kept: Inner = PrivateAttr(default_factory=lambda: Inner(size=9))

    def kept(self) -> int:
        return self._kept.size


class Child(Outer):
    more: Middle = Middle(name="c")


def main() -> None:
    print(repr(Middle()))
    print(repr(Outer()))
    print(repr(Child()), Child().kept())
    print(repr(Child.model_validate_json('{"middle": {"inner": {"size": 3}}, "maybe": null}')))
    print(Outer(maybe=Inner(size=1)).model_dump_json())
    print(Outer().model_dump_json(exclude_defaults=True))
    print(Outer(middle=Middle(name="x")).model_dump_json(exclude_unset=True))


if __name__ == "__main__":
    main()
