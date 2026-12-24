import json
import sys


def main() -> None:
    json.dump([1], open("a.json", "w"))
    json.dump([1])
    print(json.dump([1], sys.stdout))
    print(json.load())


if __name__ == "__main__":
    main()
