from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from typing import Any


@dataclass
class V:
    value: str | int | list[V] | None = None

    def one(self) -> dict[str, Any]:
        d: dict[str, Any] = {"value": []}
        if not isinstance(self.value, list):
            d["value"] = copy.deepcopy(self.value)
        return d

    def two(self) -> dict[str, Any]:
        d: dict[str, Any] = {"value": []}
        d["value"] = copy.deepcopy(self.value)
        return d


def main() -> None:
    print(json.dumps([V("a").one(), V(3).one(), V().one()]))
    print(json.dumps([V("a").two(), V(3).two(), V().two()]))
    print(json.dumps(V([]).two()))


if __name__ == "__main__":
    main()
