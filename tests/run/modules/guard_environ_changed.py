import os
import subprocess
from os import environ


def child(name: str) -> str:
    return subprocess.run(["printenv", name], capture_output=True, text=True, check=False).stdout.strip()


def named(key: str) -> str:
    print("key", key)
    return key


def value(text: str) -> str:
    print("value", text)
    return text


def main() -> None:
    os.environ["TT_FIRST"] = "one"
    environ[named("TT_SECOND")] = value("é two")
    print(os.environ["TT_FIRST"], os.environ.get("TT_SECOND"), child("TT_SECOND"))
    os.environ["TT_FIRST"] += ":more"
    print(os.environ.setdefault("TT_FIRST", "kept"), os.environ.setdefault("TT_THIRD", "made"))
    os.environ.setdefault("TT_FOURTH", "4")
    os.environ.update({"TT_FIFTH": "5", "TT_FIRST": "again"})
    os.environ.update(TT_SIXTH="6")
    print({k: v for k, v in dict(os.environ).items() if k.startswith("TT_")})
    print(os.environ.pop("TT_FIFTH"), os.environ.pop("TT_FIFTH", None), os.environ.pop("TT_FIFTH", "none"))
    os.environ.pop("TT_SIXTH", None)
    del os.environ["TT_FIRST"]
    print("TT_FIRST" in os.environ, sorted(k for k in os.environ if k.startswith("TT_")))
    try:
        del os.environ["TT_FIRST"]
    except KeyError as err:
        print("missing", err)
    try:
        os.environ.pop("TT_FIRST")
    except KeyError as err:
        print("missing", err)
    for key in ("a=b", "a\0b"):
        try:
            os.environ[key] = "x"
        except ValueError as err:
            print(err)


if __name__ == "__main__":
    main()
