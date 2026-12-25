import json
from typing import Any


class Wrapper:
    def __init__(self, hyphens: bool) -> None:
        self.hyphens: bool = hyphens


def main() -> None:
    w = Wrapper(True)
    a, b = True, False
    if w.hyphens is True:
        print("on")
    if (a or b) is True:
        print("either")
    if a is not False:
        print("still on")
    if b is False or a:
        print("off")
    data: dict[str, Any] = json.loads('{"ok": true, "n": 1, "no": null}')
    print(data["ok"] is True, data["n"] is True, data["no"] is not False, data.get("ok") is True)
    print(data.get("gone") is not True, data.get("gone") is False, "yes" if data.get("ok") is not False else "no")


if __name__ == "__main__":
    main()
