import os
from os import environ, path
from os.path import join as together


def fill(name: str) -> None:
    os.environ[name] = "filled"


def main() -> None:
    fill("TT_A")
    env = os.environ
    env["TT_B"] = "b"
    print(environ["TT_A"], os.environ["TT_B"], path.basename("/a/b.txt"), together("x", "y"))
    print(os.environ.pop("TT_A"), os.environ.pop("TT_A", "gone"), os.environ.pop("TT_A", None))
    print(os.environ.setdefault("TT_C", "c"), os.environ.setdefault("TT_C", "d"))
    os.environ.update({"TT_D": "1", "TT_E": "2"})
    os.environ.update(TT_F="3")
    print(sorted(k for k in os.environ if k.startswith("TT_")))
    print({k: v for k, v in os.environ.items() if k.startswith("TT_")} == {"TT_B": "b", "TT_C": "c", "TT_D": "1", "TT_E": "2", "TT_F": "3"})
    copy = {**os.environ, "TT_B": "other"}
    print(copy["TT_B"], os.environ["TT_B"], len(copy) == len(os.environ))
    del os.environ["TT_B"]
    os.environ["TT_C"] += "!"
    print("TT_B" in os.environ, os.environ["TT_C"])
    for bad in ("", "A=B"):
        try:
            os.environ[bad] = "1"
        except (OSError, ValueError) as e:
            print(type(e).__name__)
    try:
        del os.environ["TT_B"]
    except KeyError as e:
        print("missing", e)
    found = os.environ.copy()
    found["TT_Z"] = "z"
    print("TT_Z" in os.environ)
    if os.environ.get("TT_C"):
        print("set")


if __name__ == "__main__":
    main()
