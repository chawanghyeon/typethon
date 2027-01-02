import json
from typing import Any, Literal


def main() -> None:
    held: dict[str, Any] = json.loads('{"mode": "fast", "level": 2, "all": ["slow", "fast"], "other": "none"}')
    mode: Literal["fast", "slow"] = held["mode"]
    level: Literal[1, 2] | None = held["level"]
    every: list[Literal["fast", "slow"]] = held["all"]
    print(mode, level, every)


if __name__ == "__main__":
    main()
