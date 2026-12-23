import json


def main() -> None:
    print(json.dumps([1], indent="  "), json.loads("{}", strict=True), json.dumps([1], cls=int))
    print(json.dump, json.JSONDecodeError)
    print(json.dumps([1], default=lambda x: str(x)))


if __name__ == "__main__":
    main()
