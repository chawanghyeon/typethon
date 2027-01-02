import json
from functools import partial


class Point:
    def __init__(self) -> None:
        self.x: int = 1


class Encoder(json.JSONEncoder):
    pass


def main() -> None:
    print(json.dumps(Point()))
    print(json.dumps({"a": {1, 2}}))
    print(json.dumps({(1, 2): 3}))
    print(json.dumps([b"a"]))
    print(json.loads(3))
    count: bytes = json.loads("1")
    print(count)
    dump = partial(json.dumps, indent=2)
    print(dump([1]))


if __name__ == "__main__":
    main()
