import json


def main() -> None:
    found = json.loads('{"lines": ["a", "b", "c"], "picked": [1, 3]}')
    for at in found["picked"]:
        print(found["lines"][at - 1])
    print([found["lines"][at - 1] for at in found["picked"]])


if __name__ == "__main__":
    main()
