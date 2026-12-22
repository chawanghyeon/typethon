from pydantic import BaseModel

EXAMPLES = {"examples": [{"name": "Foo"}]}


class Item(BaseModel):
    model_config = {"json_schema_extra": EXAMPLES}

    name: str


item = Item(name="Foo")
print(item)
