from collections import defaultdict


def by_letter(names: list[str]) -> defaultdict[str, list[str]]:
    letters = defaultdict(list)
    for name in names:
        letters[name[0].upper()].append(name)
    return letters


def main() -> None:
    for letter, held in sorted(by_letter(["b", "a", "B"]).items()):
        print(letter, held)


if __name__ == "__main__":
    main()
