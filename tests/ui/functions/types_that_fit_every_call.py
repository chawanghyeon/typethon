import json


def render(value, compact):
    text = json.dumps(value)
    return text if compact else text + "."


def shown(value):
    if isinstance(value, dict):
        return json.dumps(value)
    return str(value)


def both(row):
    return shown(row) + shown("end")


def longest(names):
    size = 0
    for name in names:
        size = max(size, len(name))
    return size


def distinct(names):
    return longest({name for name in names})


def report(error):
    print(f"failed: {error}")


def number(text):
    try:
        return int(text)
    except ValueError as error:
        report(error)
        return 0


def main() -> None:
    print(render({"a": 1}, True), render("text", False))
    print(both({"b": 2}))
    print(distinct(["one", "three", "one"]))
    print(number("7"), number("x"))


if __name__ == "__main__":
    main()
