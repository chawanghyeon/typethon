import json


def cell(value):
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    return json.dumps(value)


def rows(key, held, out: list[str]):
    if isinstance(held, list):
        for item in held:
            rows(key, item, out)
        return
    if not isinstance(held, dict):
        out.append(f"{key}={cell(held)}")
        return
    for name in held:
        rows(f"{key}.{name}", held[name], out)


def main() -> None:
    out: list[str] = []
    rows("top", json.loads('{"a": [1, null, " x "], "b": {"c": "@y"}}'), out)
    print(out)
    print(cell("  z "))


if __name__ == "__main__":
    main()
