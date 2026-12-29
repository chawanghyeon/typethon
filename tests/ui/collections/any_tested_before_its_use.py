import json


def seconds(line: str) -> str:
    entry = json.loads(line)
    stamp = entry.get("at")
    text = stamp if isinstance(stamp, str) else f"{stamp / 1000:.1f}"
    return text


def main() -> None:
    print(seconds('{"at": "now"}'), seconds('{"at": 2500}'))


if __name__ == "__main__":
    main()
