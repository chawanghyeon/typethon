import json
from typing import Any


def live(n: int) -> dict[str, Any]:
    return {"n": n}


def rows(n: int) -> list[dict[str, Any]]:
    return [{"n": n}]


def run(cmd: str) -> None:
    match cmd:
        case "live":
            result = live(1)
        case "rows":
            result = rows(2)
        case _:
            raise NotImplementedError
    print(json.dumps(result, indent=2))


def main() -> None:
    run("live")
    run("rows")


if __name__ == "__main__":
    main()
