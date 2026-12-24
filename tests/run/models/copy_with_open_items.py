from pydantic import BaseModel


class Out(BaseModel):
    id: str


class More(Out):
    blocks: list[str]


class Page(BaseModel):
    total: int
    items: list[Out]
    first: Out | None = None


def main() -> None:
    items: list[Out] = [Out(id="a"), More(id="b", blocks=["c"])]
    page = Page(total=1, items=items)
    print(page.model_dump_json(), More(id="x", blocks=[]).model_dump_json())
    other = page.model_copy(deep=True, update={"total": 3})
    print(other, other.items[1])


if __name__ == "__main__":
    main()
