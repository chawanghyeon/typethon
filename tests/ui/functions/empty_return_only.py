import json


def nothing():
    return []


def perhaps(found: bool):
    if not found:
        return None
    return []


def main() -> None:
    print(json.dumps(nothing()))
    print(perhaps(True), perhaps(False))


if __name__ == "__main__":
    main()
