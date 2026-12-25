from collections import Counter


def merged(first: list[int], second: list[int]) -> list[int]:
    out = [n for n in first]
    out.extend(n for n in second if n not in out)
    return out


def counted(words: list[str]) -> int:
    seen: Counter[str] = Counter()
    seen.update(word for word in words if word not in seen)
    return len(seen)


def main() -> None:
    print(merged([1, 2], [2, 3, 3]))
    print(counted(["a", "a"]))


if __name__ == "__main__":
    main()
