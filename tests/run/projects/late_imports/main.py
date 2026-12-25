import datetime
import sys

from store import Store, find


def report(kind: str) -> str:
    if kind == "json":
        import json

        return json.dumps({"kind": kind})
    from views import render as show

    return show(kind)


def loud() -> None:
    from views import TITLE, render

    print(render("loud").upper(), TITLE)


def loop(n: int) -> int:
    import json
    from os.path import basename, join

    json_text = json.dumps([1, 2])
    print(n, report("json"), report("text"), json_text, basename(join("a", "b")))
    loud()
    store = Store("s")
    print(store.describe(), find([store], "s"))
    print(datetime.date(2024, 1, 2))
    name = "s"
    if name != "s":
        from store import main as run

        run()
    return 0


def main() -> None:
    if loop(1) != 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
