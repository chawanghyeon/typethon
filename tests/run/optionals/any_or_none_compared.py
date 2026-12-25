import json
from typing import Any


def rows(d: dict[str, Any], key: str) -> None:
    marker = " *" if key == d.get("k") else ""
    print(marker, key != d.get("z"), d.get("k") == key, d.get("n") == 3, 3 == d.get("n"))
    print(d.get("k") in ("ja", "en"), d.get("z") in ("ja", "en"), d.get("n") in (1, 3), d.get("k") not in ["ja", "en"])
    print(isinstance(d.get("m"), dict), isinstance(d["m"], dict), isinstance(d.get("z"), dict))
    for k, v in d.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            print(k)


def flags(args: list[Any]) -> None:
    print("--demo" in args, "x" not in args, 3 in args)


def main() -> None:
    d: dict[str, Any] = json.loads('{"k": "ja", "n": 3, "m": {"x": 1}}')
    rows(d, "ja")
    rows(d, "en")
    flags(["--demo", 3])


if __name__ == "__main__":
    main()
