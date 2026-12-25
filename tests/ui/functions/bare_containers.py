import json


def flag(args: list) -> str:
    return next((a for a in args if a.startswith("--")), "")


def pay(args: list) -> None:
    rest = [a for a in args[1:] if not a.startswith("--")]
    print(rest, flag(args))


def headers(token: str) -> dict:
    made = {"X-Token": token, "Accept": "json"}
    return made


def body(token: str) -> dict:
    return {"token": token, "count": 1}


def send(fields: dict[str, str], content: dict) -> None:
    print(", ".join(f"{k}: {v}" for k, v in fields.items()), json.dumps(content))


def main() -> None:
    pay(["pay", "10", "--fast"])
    send(headers("a"), body("a"))


if __name__ == "__main__":
    main()
