import json


def main() -> None:
    spec = json.loads('["a", "b"]')
    print(sorted(set(spec)))


if __name__ == "__main__":
    main()
