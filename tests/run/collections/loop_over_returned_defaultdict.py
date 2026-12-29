from collections import defaultdict


def by_letter(names: list[str]) -> defaultdict[str, list[str]]:
    letters = defaultdict(list)
    for name in names:
        letters[name[0].upper()].append(name)
    return letters


def main() -> None:
    names = ["b", "a", "B"]
    for letter, held in by_letter(names).items():
        print(letter, held)
    for held in by_letter(names).values():
        print(len(held))
    print(sum(len(held) for held in by_letter(names).values()))
    print({letter: len(held) for letter, held in by_letter(names).items()})


if __name__ == "__main__":
    main()
