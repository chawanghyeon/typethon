import tinypkg

tinypkg.VERSION = "2.0"  # type: ignore


def told(name: str) -> str:
    print("told", name)
    return name


def kept(given: list[str]) -> None:
    names = given.copy()
    tinypkg.box("text").n = names.copy()
    names.append("last")
    tinypkg.NAMES = names


def refused() -> None:
    try:
        tinypkg.VERSION["key"] = 1  # type: ignore
    except TypeError as e:
        print(e)
    try:
        tinypkg.VERSION.key = None  # type: ignore
    except AttributeError as e:
        print(str(e).split(" and ")[0])


def main() -> None:
    print(str(tinypkg.VERSION))
    tinypkg.__dict__[told("MADE")] = told("value")
    print(str(tinypkg.MADE))
    tinypkg.TABLE = {"a": [1, 2]}
    tinypkg.TABLE["b"] = [3]
    tinypkg.TABLE["a"][0:1] = (7, 8, 9)
    setattr(tinypkg, told("TABLE"), {"a": [8], "c": []})
    table: dict[str, list[int]] = tinypkg.TABLE
    print(table)
    kept(["ann"])
    names: list[str] = tinypkg.NAMES
    print(names)
    refused()
