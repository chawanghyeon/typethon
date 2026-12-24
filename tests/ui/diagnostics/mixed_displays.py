RULES = [
    {"vendor": "a", "price": 0.1, "patterns": []},
    {"vendor": "b", "price": 0.2, "patterns": ["x"]},
]
TABLE = {"a": {"n": 1, "name": "x"}, "b": {"n": 2, "name": "y"}}


class Doc:
    def __init__(self) -> None:
        self.info = {"name": "x", "n": 1}


def health(score: int):
    out = {"status": "ok", "score": 100, "checks": [], "more": {}}
    out["checks"].append({"name": "x", "ok": False})
    out["score"] = score
    return out


def made(kind: str):
    return {"kind": kind, "n": 1}


def shown(info) -> str:
    return str(info["name"])


def main() -> None:
    for rule in RULES:
        print(rule["vendor"], rule["price"], len(rule["patterns"]))
    print(health(3), TABLE["a"]["n"], Doc().info, made("k"))
    print(shown({"name": "x", "n": 1}))
    for name, row in TABLE.items():
        print(name, row["name"])


if __name__ == "__main__":
    main()
