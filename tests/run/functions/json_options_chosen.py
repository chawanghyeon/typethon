import json


def show(data: dict[str, int], pretty: bool, width: int | None) -> None:
    print(json.dumps(data, indent=2 if pretty else None))
    print(json.dumps(data, indent=width))
    print(json.dumps(data, sort_keys=pretty))
    print(json.dumps(data, separators=(",", ":") if pretty else None))
    print(json.dumps({"é": 1}, ensure_ascii=not pretty))


def main() -> None:
    show({"b": 1, "a": 2}, True, 3)
    show({"b": 1, "a": 2}, False, None)


if __name__ == "__main__":
    main()
