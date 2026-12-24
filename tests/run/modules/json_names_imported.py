import json as js
from json import dumps as d
from json import loads


def main() -> None:
    x: dict[str, int] = loads('{"a": 1}')
    print(x, d(x), js.dumps(x))


if __name__ == "__main__":
    main()
