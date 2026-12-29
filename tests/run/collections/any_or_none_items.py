import json
from typing import Any


def convert(data: dict[str, Any]) -> dict[str, Any]:
    out = {
        "model": data.get("model"),
        "stream": data.get("stream", False),
    }
    if "tools" in data:
        out["tools"] = []
        for t in data["tools"]:
            out["tools"].append({"name": t})
    print(out.get("tools", []))
    return out


def single(data: dict[str, Any]) -> dict[str, Any]:
    out = {"model": data.get("model")}
    out["n"] = 3
    out["tools"] = [1]
    out["tools"].append(2)
    return out


def listed(rows: list[dict[str, Any]]) -> None:
    names = [r.get("name") for r in rows]
    firsts = [rows[0].get("name"), rows[0].get("size")]
    by_name: dict[str, Any] = {r["id"]: r.get("name") for r in rows}
    seen = []
    for r in rows:
        seen.append(r.get("size"))
    print(names, firsts, by_name, seen, names[0] is None, [n for n in names if n is not None])


def main() -> None:
    listed(json.loads('[{"id": "a", "size": 3}, {"id": "b", "name": "n"}]'))
    print(convert(json.loads('{"model": "m", "tools": ["a", "b"]}')))
    print(single(json.loads("{}")))


if __name__ == "__main__":
    main()
