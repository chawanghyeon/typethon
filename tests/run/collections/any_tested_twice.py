import json
from typing import Any


def problems(front: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    tokens = front.get("tokens")
    if "tokens" in front and (not isinstance(tokens, int) or isinstance(tokens, bool) or tokens < 1):
        errors.append(f"tokens: {tokens}")
    names = front.get("names")
    if names is not None:
        for name in names:
            if not isinstance(name, str) or not name:
                errors.append("name")
    seen = set()
    for name in ("a", "b", "a"):
        if name in seen:
            errors.append(name)
        seen.add(name)
    first = front
    first = {"tokens": 1}
    errors.append(str(len(first)))
    return errors


def main() -> None:
    for text in ('{"tokens": true}', '{"tokens": 5}', '{"tokens": "x", "names": ["a", ""]}', "{}", '{"tokens": 0}'):
        front: dict[str, Any] = json.loads(text)
        print(problems(front))


if __name__ == "__main__":
    main()
