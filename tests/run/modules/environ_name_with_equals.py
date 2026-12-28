import os


def looked(name: str) -> None:
    print(repr(name), os.environ.get(name), os.getenv(name, "none"), name in os.environ)
    try:
        print(os.environ[name])
    except KeyError as e:
        print("KeyError", e)


def main() -> None:
    os.environ["TT_LIB2_EQ"] = "abc=1"
    for name in ["TT_LIB2_EQ", "TT_LIB2_EQ=abc", "TT_LIB2_EQ=", "TT_LIB2_EQ=x"]:
        looked(name)


if __name__ == "__main__":
    main()
