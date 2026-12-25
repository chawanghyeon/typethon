from pydantic import BaseModel, ValidationError


class Item(BaseModel):
    name: str


def main() -> None:
    for text in ('{"name": 1}', '{"name"'):
        try:
            Item.parse_raw(text)
        except ValidationError as error:
            print(error.error_count(), error.title)
            for found in error.errors(include_url=False):
                print(found["type"], found["loc"], found["msg"])


if __name__ == "__main__":
    main()
