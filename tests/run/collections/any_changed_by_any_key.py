import json
from typing import Any


def table() -> Any:  # noqa: ANN401
    x: Any = json.loads('{"a": {"b": {}}}')
    return x


def one_level(k: Any) -> None:  # noqa: ANN401
    x = table()
    try:
        x[k]["c"] = 1
        print(x)
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)


def two_levels(k: Any) -> None:  # noqa: ANN401
    x = table()
    try:
        x["a"][k]["b"] = 1
        print(x)
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)
    try:
        x[k]["a"]["b"] = 1
        print(x)
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)


def made_on_the_way(k: Any) -> None:  # noqa: ANN401
    x = table()
    try:
        x.setdefault("q", {}).setdefault(k, []).append(1)
        print(x)
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)


def whole(k: Any) -> None:  # noqa: ANN401
    x = table()
    try:
        print(k in x)
        print(x[k])
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)
    try:
        x[k] = 1
        print(x)
        del x[k]
        print(x)
    except (TypeError, KeyError) as e:
        print(type(e).__name__, e)


def main() -> None:
    for text in ["[]", '["z"]', '["z", 5]', '["a", "b"]', '{"a": 1}', '"a"', "1", "null"]:
        k: Any = json.loads(text)
        one_level(k)
        two_levels(k)
        made_on_the_way(k)
        whole(k)
    names: Any = {"k": {"n": 0}}
    for key in ["k", "k"]:
        names[key]["n"] = 2
        names[f"{key}"]["m"] = [1]
        names[key]["m"].append(2)
    print(names)


if __name__ == "__main__":
    main()
