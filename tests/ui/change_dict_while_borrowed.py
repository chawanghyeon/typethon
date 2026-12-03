def main() -> None:
    d = {"a": [1]}
    xs = d["a"]
    d["b"] = [2]
    print(xs)
