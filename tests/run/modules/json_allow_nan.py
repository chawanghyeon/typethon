import json
import tempfile
from pathlib import Path
from typing import Any


def refused(value: Any, sort: bool) -> None:  # noqa: ANN401
    try:
        print(json.dumps(value, allow_nan=False, sort_keys=sort))
    except ValueError as e:
        print(e)


def strictly(xs: list[float], allow: bool) -> str:
    return json.dumps(xs, allow_nan=allow)


def main() -> None:
    refused({"a": [1, 2.5, None], "b": "NaN"}, False)
    refused([1.0, float("nan")], False)
    refused({"b": float("inf"), "a": {"c": -float("inf")}}, True)
    print(strictly([1.5, float("nan")], True))
    try:
        strictly([1.5, float("inf")], False)
    except ValueError as e:
        print(type(e).__name__, e)
    try:
        json.dumps({"x": float("nan")}, indent=2, allow_nan=False)
    except ValueError as e:
        print(e)
    print(json.dumps({"x": 0.1}, indent=2, allow_nan=False))
    print(json.dumps([float("inf")], allow_nan=True))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "out.json"
        with path.open("w") as f:
            json.dump({"x": [0.5]}, f, allow_nan=False)
        print(path.read_text())
        try:
            with path.open("w") as f:
                json.dump([float("nan")], f, allow_nan=False)
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
