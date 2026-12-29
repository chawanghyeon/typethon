import json
from itertools import groupby


def grouped(text: str) -> str:
    out: list[str] = []
    for is_list, group in groupby(text.splitlines(), key=lambda line: line.startswith("* ")):
        if is_list:
            out.append("<ul>" + "".join(f"<li>{line[2:]}</li>" for line in group) + "</ul>")
            continue
        out.extend(group)
    return "\n".join(out)


def lengths(words: list[str]) -> dict[str, list[str]]:
    kept: dict[str, list[str]] = {}
    for long, group in groupby(sorted(words, key=len), key=lambda word: len(word) > 3):
        kept[str(long)] = list(group)
    return kept


def main() -> None:
    print(grouped("one\n* two\n* three\nfour"))
    print(json.dumps(lengths(["pear", "fig", "plum", "apple", "kiwi"])))


if __name__ == "__main__":
    main()
