from typing import Any

from typethon import own


def send(path: str, params: dict[str, Any] | None = None, body: list[Any] | dict[str, Any] | None = None) -> str:
    return f"{path} {params} {body}"


def kept(params: own[dict[str, Any]]) -> dict[str, Any]:
    params["more"] = [1, None]
    return params


def report(names: list[str]) -> dict[str, Any]:
    found = {"names": [n.upper() for n in names]}
    return found


def rows(data: list[dict[str, Any]]) -> int:
    return sum(len(row) for row in data)


class Client:
    def __init__(self, headers: own[dict[str, Any]]) -> None:
        self.headers: dict[str, Any] = headers


def main() -> None:
    params = {"a": "x"}
    params["b"] = "y"
    print(send("p", params), send("q"), send("r", {"n": 1}))
    flags: dict[str, bool] | None = {"on": True}
    print(send("f", flags), send("g", None, ["a", "b"]))
    many = ["a", "b"]
    print(send("m", None, many), many, params)
    json_data = {}
    json_data["data"] = 1.0
    print(send("j", json_data or None))
    whole = {"k": (1, "t")}
    print(kept(whole))
    print(report(["a"]))
    print(rows([{"a": 1}, {}]), rows([{"a": x} for x in many]))
    given = [{"a": 1}, {"b": 2}]
    print(rows(given), given)
    print(Client({"h": "v"}).headers)
    all_of: dict[str, Any] = params
    print(all_of)


if __name__ == "__main__":
    main()
