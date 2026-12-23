import json


def main() -> None:
    x = {"b": [1, 2], "a": [], "é": [3]}
    print(json.dumps(x, separators=(",", ":")))
    print(json.dumps(x, separators=(",", ":"), sort_keys=True, ensure_ascii=False))
    print(json.dumps(x, separators=(", ", ": ")))
    print(json.dumps(x, indent=2, separators=(",", ": ")))
    print(json.dumps(x, separators=None, default=None))


if __name__ == "__main__":
    main()
