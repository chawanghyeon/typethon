import json


def written(value: dict[str, list[int]], compact: bool) -> str:
    return json.dumps(
        value,
        separators=(",", ":") if compact else None,
        indent=None if compact else 2,
        sort_keys=True,
    )


def main() -> None:
    value = {"size": [3, 4], "area": [12]}
    print(written(value, True))
    print(written(value, False))


if __name__ == "__main__":
    main()
