from pydantic import BaseModel, ConfigDict, ValidationError


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    size: int = 1


class Wide(Open):
    depth: int = 0


def main() -> None:
    item = Open.model_validate_json(
        '{"name": "a", "color": "red", "weight": 2.5, "tags": ["x", "y"], "inner": {"k": 1}}'
    )
    print(item.name, item.size)
    print(item.model_dump_json())
    print(len(item.model_extra))  # type: ignore
    print(sorted(item.__pydantic_extra__))  # type: ignore
    made = Open(name="b", color="blue", count=3)
    print(made.model_dump_json())
    print(made.model_dump_json(indent=2))
    print(Open(name="plain").model_dump_json())
    wide = Wide.model_validate_json('{"name": "w", "size": 4, "depth": 2, "more": [1, 2]}')
    print(wide.model_dump_json())
    try:
        Open.model_validate_json('{"color": "red"}')
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()
