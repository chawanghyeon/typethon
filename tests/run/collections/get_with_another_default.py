import json


def first(query: dict[str, list[str]], name: str) -> str | None:
    return (query.get(name) or [None])[0]


def main() -> None:
    fields: dict[str, str] = {"a": "5"}
    print(int(fields.get("a", 60)), int(fields.get("b", 60)), float(fields.get("b", 1.5)))
    kept = fields.get("c", 0)
    print(kept, fields.get("a", False), fields.get("b", False))
    query: dict[str, list[str]] = {"k": ["v"]}
    print(query.get("k", [None])[0], query.get("none", [None])[0])
    code = query.get("k", [None])[0]
    print("none" if code is None else code.upper())
    print(first(query, "k"), first(query, "none"))
    data = json.loads('{"a": ["x"], "n": null}')
    print(data.get("a", [None])[0], data.get("b", [None])[0], (data.get("n") or [None])[0])


if __name__ == "__main__":
    main()
