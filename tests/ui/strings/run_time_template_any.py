import json


def main() -> None:
    value = json.loads("[1]")
    template = "%s"
    print(template % value)


if __name__ == "__main__":
    main()
