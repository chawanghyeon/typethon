import json


def main() -> None:
    data = json.loads('{"a": [1], "b": "", "n": 3}')
    empty = "x" if data is None else ""
    print("" if not data else data["a"], empty or data["a"])
    print("s" if empty else "t" if data is None else data["a"])
    print(["s", data["a"]], {"s": "t", "u": data["a"]})
    print([1, 2, data["b"]], [empty, None if data is None else data["n"]])
    picked = 1 if empty else data["n"]
    print(picked, ["x"] if empty else data["a"])


if __name__ == "__main__":
    main()
