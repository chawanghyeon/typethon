from pydantic import BaseModel, ConfigDict


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    size: int = 1


class Wide(Open):
    depth: int = 0


def main() -> None:
    read = Open.model_validate_json('{"name": "a", "color": "red", "weight": 2}')
    print(sorted(read.model_fields_set))
    print("color" in read.model_fields_set, "size" in read.model_fields_set)
    print(read.model_dump_json(exclude_unset=True))
    made = Wide(name="b", shade="dark")
    print(sorted(made.model_fields_set), len(made.model_fields_set))
    print(made.model_dump_json(exclude_unset=True))
    print(sorted(Open(name="c").model_fields_set))


if __name__ == "__main__":
    main()
