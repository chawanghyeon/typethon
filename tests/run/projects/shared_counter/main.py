import state
from state import bump, total
from words import count_words

LINES = ["a b", "c d e"]
for line in LINES:
    bump(count_words(line))


def main() -> None:
    print(total(), state.total())
    bump(10)
    print(total())


if __name__ == "__main__":
    main()
