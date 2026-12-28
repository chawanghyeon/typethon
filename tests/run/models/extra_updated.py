from typing import Any

from pydantic import BaseModel, ConfigDict


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    size: int = 1


class Wide(Open):
    depth: int = 0


def main() -> None:
    item = Open.model_validate_json('{"name": "a", "color": "red"}')
    changes: dict[str, Any] = {"size": 5, "color": "blue", "shade": "dark", "tags": [1, 2]}
    changed = item.model_copy(update=changes)
    print(changed.model_dump_json(), sorted(changed.model_extra))  # type: ignore
    print(item.model_dump_json())
    print(item.model_copy(update={"color": "green", "weight": 2, "name": "b"}).model_dump_json())
    wide = Wide(name="w", more=True)
    print(wide.model_copy(update={"depth": 3, "color": "grey"}).model_dump_json())
    print(wide.model_copy(update=changes).model_dump_json())
    none: dict[str, Any] = {}
    print(item.model_copy(update=none).model_dump_json())


if __name__ == "__main__":
    main()
