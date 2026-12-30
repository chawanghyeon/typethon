from pydantic import BaseModel, field_serializer, model_serializer


class Whole(BaseModel):
    a: int
    b: int

    @model_serializer
    def shown(self) -> dict[str, int]:
        return {"a": self.a, "b": self.b}


class Holder(BaseModel):
    whole: Whole
    tags: list[str] = ["x", "y"]
    n: int = 1

    @field_serializer("tags")
    def numbered(self, tags: list[str]) -> dict[str, int]:
        return {t: i for i, t in enumerate(tags)}


def main() -> None:
    h = Holder(whole=Whole(a=1, b=2))
    print(h.model_dump_json(include={"whole": {"a"}}), h.model_dump(exclude={"whole": {"a"}, "n": True}))
    print(h.whole.model_dump_json(include={"b"}))
    print(h.model_dump_json(include={"tags": {"x"}}), h.model_dump_json(exclude={"tags": {"x"}}))


if __name__ == "__main__":
    main()
