import string
from string import capwords


def main() -> None:
    print(
        [capwords("  the quick\tbrown  FOX "), capwords("a-b-cD", "-"), capwords("", None), string.capwords("été ß x")]
    )
    print([capwords("one,,two , three", ","), capwords("  a  b ", " ")])


if __name__ == "__main__":
    main()
