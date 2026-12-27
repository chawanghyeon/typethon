import json
from typing import Any, cast

from typethon import own


class Spec:
    def __init__(self, data: own[dict[str, Any]]) -> None:
        self.data = data

    def paths(self) -> dict[str, Any]:
        return cast(dict[str, Any], self.data.get("paths", {}))

    def count(self) -> int | None:
        value = self.data.get("count")
        if value is None:
            return None
        return cast(
            int,
            value,
        )


def main() -> None:
    text = '{"paths": {"/a": 1}, "count": 3, "title": "t"}'
    data = cast("dict[str, Any]", json.loads(text))
    title: str = cast(str, data["title"])
    spec = Spec(data)
    print(title, spec.paths(), spec.count())


if __name__ == "__main__":
    main()
