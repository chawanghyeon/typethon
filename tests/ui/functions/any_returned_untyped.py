import json


def read(text: str):
    if text == "":
        return "nothing"
    data = json.loads(text)
    return data.get("data", data)


def either(text: str, plain: bool):
    return text if plain else json.loads(text)


def main() -> None:
    found = read('{"data": {"n": 1}}')
    print(isinstance(found, dict), read(""), either("[1]", False))


if __name__ == "__main__":
    main()
