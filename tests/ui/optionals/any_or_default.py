import json
from typing import Any

BASE = "http://x"


def url(config: dict[str, Any]) -> str:
    return (config.get("base_url") or BASE).rstrip("/")


def model(payload: Any) -> str:
    name = (payload.get("model") or "").lower()
    if (payload.get("kind") or payload.get("type") or "x").startswith("x"):
        return name + "!"
    return name


def level(args: dict[str, Any]) -> str:
    return args.get("log_level", args.get("ll", "INFO")).upper()


def main() -> None:
    print(url({}), url({"base_url": "http://b/"}))
    print(model(json.loads('{"model": "GPT", "kind": "xx"}')), model({}), level({"ll": "debug"}))


if __name__ == "__main__":
    main()
