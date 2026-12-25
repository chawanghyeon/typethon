import json
from typing import Any


def heads() -> dict[str, str]:
    return {"x": "y"}


def get(path: str, signed: bool) -> tuple[int, dict[str, Any]]:
    debug = {"request_uri": path}
    if signed:
        sign = heads()
        debug["data"] = sign.pop("x")
        debug["signed"] = True
    else:
        debug["signed"] = False
    return 1, debug


def rates(rows: dict[str, str]) -> dict[str, float | None]:
    output = {}
    for label, raw in rows.items():
        if raw == "-":
            output[label] = None
            continue
        output[label] = float(raw)
    return output


def main() -> None:
    print(json.dumps(get("a", True)[1]), get("b", False)[1])
    print(rates({"a": "-", "b": "2.5"}))


if __name__ == "__main__":
    main()
