import json


def main() -> None:
    ratio: float = json.loads("1" * 5000 + "e-4999")
    small: float = json.loads("[" + "1" * 5000 + ".5e-4999]")[0]
    print(ratio, small)
    try:
        print(json.loads("1" * 5000))
    except ValueError:
        print("ValueError")


if __name__ == "__main__":
    main()
