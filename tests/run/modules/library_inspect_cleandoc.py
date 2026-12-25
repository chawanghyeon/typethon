import inspect
from inspect import cleandoc

USAGE = """Copy files.

    Give the source first.
      Then the target.

    """


def main() -> None:
    print(repr(cleandoc(USAGE)))
    print(repr(inspect.cleandoc("\n\n\tone\n\t  two\n")))
    print(repr(cleandoc("")), repr(cleandoc("   one line  ")), repr(cleandoc("a\n b\n  c")))


if __name__ == "__main__":
    main()
