from pydantic import BaseModel, Field, RootModel, ValidationError


class Tags(RootModel[list[str]]):
    pass


class Percent(RootModel[int]):
    root: int = Field(ge=0, le=100)


class Page(BaseModel):
    title: str
    tags: Tags
    done: Percent


def build(raw: int) -> str:
    try:
        return repr(Percent(raw))
    except ValidationError as e:
        return str(e)


def read(text: str) -> str:
    try:
        return repr(Page.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    t = Tags(["a", "b"])
    print(t, repr(t), t.root)
    print(t.model_dump_json(), Tags(root=[]).model_dump_json())
    print(build(50))
    print(build(150))
    page = Page(title="p", tags=Tags(["x"]), done=Percent(7))
    print(page, page.model_dump_json())
    print(read('{"title": "q", "tags": ["u", "v"], "done": 100}'))
    print(read('{"title": "q", "tags": ["u", 3], "done": 101}'))
    print(read('{"title": "q", "tags": "u", "done": "5"}'))
    print(repr(Tags.model_validate_json('["k"]')))
    try:
        Percent.model_validate_json("150")
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()
