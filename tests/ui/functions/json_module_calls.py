import json


def main() -> None:
    print(json.dumps([1], indent="  "), json.loads("{}", strict=True), json.dumps([1], default=str))
    print(json.dump, json.JSONDecodeError)


if __name__ == "__main__":
    main()
