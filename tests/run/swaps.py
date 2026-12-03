from typethon import inout


def sort_words(words: inout[list[str]]) -> None:
    n = len(words)
    for i in range(n):
        for j in range(n - 1 - i):
            if words[j] > words[j + 1]:
                words[j], words[j + 1] = words[j + 1], words[j]


def main() -> None:
    words = ["pear", "fig", "apple", "kiwi"]
    sort_words(words)
    print(words)
    a = "left"
    b = "right"
    a, b = b, a
    print(a, b)
    nums = [1, 2, 3, 4, 5]
    last = nums.pop(-1)
    first = nums.pop(0)
    nums.insert(1, 10)
    nums.insert(-1, 20)
    nums.insert(100, 30)
    nums.insert(-100, 40)
    print(last, first, nums)
    moved = words.pop(2)
    words.insert(0, moved)
    print(words)


if __name__ == "__main__":
    main()
