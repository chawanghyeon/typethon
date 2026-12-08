from typethon import own


def label(n: int) -> str:
    return "n" + str(n)


def first_long(words: list[str], size: int) -> str:
    for w in words:
        if len(w + "") >= size:
            return w + "?"
    return "none"


def pick(flag: bool, a: own[list[int]], b: own[list[int]]) -> list[int]:
    if flag:
        return a
    return b


def main() -> None:
    words = ["a", "bbb", "cc"]
    print(first_long(words, 2), first_long(words, 9))
    count = 0
    i = 0
    while label(i) != "n5":
        if label(i) == "n2" or label(i + 100) == "x":
            i += 1
            continue
        if i > 3 and label(i) + "" == "n4":
            break
        count += len(label(i))
        i += 1
    print(count, i)
    keep = [1]
    if count > 0:
        moved = keep
        print(moved)
    else:
        print(keep)
    print(pick(True, [1], [2]), pick(False, [1], [2]))
    for row in [[label(1)], [label(2), label(3)]]:
        for cell in row:
            if cell == "n2":
                break
            print(cell)
    text = label(7) if count > 100 else label(8)
    print(text, label(3) if len(text) > 1 else text)


if __name__ == "__main__":
    main()
