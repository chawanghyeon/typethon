import json
from functools import partial


def show(data: dict[str, int], wide: bool) -> str:
    if wide:
        dump = partial(json.dumps, indent=4)
    else:
        dump = partial(json.dumps, indent=2)
    return dump(data)


def main() -> None:
    print(show({"a": 1}, True))


if __name__ == "__main__":
    main()
