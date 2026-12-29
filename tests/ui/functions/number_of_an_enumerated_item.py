import json


def place(number, name):
    return f"{number:>3} {name}"


def pair(size, word):
    return size * 2 + len(word)


def main() -> None:
    rows = json.loads('["a", "b"]')
    for number, name in enumerate(rows, start=1):
        print(place(number, name))
    for size, word in zip([1, 2], rows):
        print(pair(size, word))


if __name__ == "__main__":
    main()
