import json
from typing import Any


def rows(text: str) -> list[dict[str, Any]]:
    return json.loads(text)


def main() -> None:
    entries = rows('[{"h": "a", "x": ["p"]}, {"h": "a", "x": []}]')
    print(len({e["h"] for e in entries}))
    print(len({e["h"].strip() for e in entries}))
    recent = [e["h"] for e in entries[-5:]]
    print(len(set(recent)) == len(recent))
    first = entries[0]
    print(first["x"] + ["q"])


if __name__ == "__main__":
    main()
