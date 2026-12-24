import json


def main() -> None:
    a: dict[str, int | str] = {"a": 1, "b": "x"}
    b: dict[str, int | float | bool | str | None] = {"a": 1, "b": 2.5, "c": True, "d": None}
    c: list[int | str] = [1, "x"]
    d: list[int | list[str]] = [1, ["x"]]
    e: int | None = 4
    print(json.dumps(a), json.dumps(b), json.dumps(c), json.dumps(d), json.dumps(e))
    print(json.dumps(b, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps(b, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
