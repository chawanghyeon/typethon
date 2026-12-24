import json
from typing import Any


def load() -> Any:
    return json.loads('{"s": "Text", "n": 3, "p": [{"name": "Ab", "v": 2}], "l": ["a"]}')


def shout(row: Any, d: dict[str, Any]) -> str:
    name = row["name"]
    title = d.get("title", "None").strip()
    return name.upper() + title


def main() -> None:
    x = load()
    print(x["s"].lower(), x["n"] / 2, x["s"] + "!", 1.5 * x["n"])
    print("a " + x["s"], round(x["n"] / 3, 2))
    print(x["n"] + 1)
    print([p["name"].lower() for p in x["p"]])
    for p in x["p"]:
        if p["name"].startswith("A") and p["name"].endswith("b"):
            print(p.get("name").title())
        print(f"{p['name'].upper()}")
    for item in x["l"]:
        print(item.upper())
    x["n"] += 1
    x["n"] = x["n"] - 1
    print(shout(x["p"][0], x), -x["n"], abs(x["n"]), round(x["n"]), "%d" % x["n"])
    print({p["name"]: p["v"] for p in x["p"]})
    print(x["n"] * 60, x["s"] * 2, sum(x["l"]), x["s"].nope())


if __name__ == "__main__":
    main()
