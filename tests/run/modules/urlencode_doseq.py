from urllib.parse import urlencode


def shown(query: dict[str, list[str]], repeated: bool) -> str:
    return urlencode(query, doseq=repeated)


def main() -> None:
    query = {"tag": ["a b", "c"], "n": ["1"], "none": []}
    for repeated in (True, False):
        print(shown(query, repeated), urlencode(query, repeated, "[]' "))


if __name__ == "__main__":
    main()
