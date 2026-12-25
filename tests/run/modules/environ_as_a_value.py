import os
from collections.abc import Mapping


def load(env: Mapping[str, str] = dict(os.environ)) -> str:
    return env.get("TT_HELD", "none")


def child(name: str) -> dict[str, str]:
    return dict(os.environ, TT_CHILD=name)


def merged() -> int:
    found = {"TT_X": "1"}
    found.update(os.environ)
    return len(found) - len(os.environ)


def main() -> None:
    print(load({"TT_HELD": "given"}), load())
    print(child("one")["TT_CHILD"], "TT_CHILD" in os.environ, merged())


if __name__ == "__main__":
    main()
