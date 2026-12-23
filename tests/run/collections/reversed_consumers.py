def digits(n: int) -> list[str]:
    parts: list[str] = []
    while n > 0:
        parts.append(str(n % 10))
        n //= 10
    return parts


def main() -> None:
    parts = ["a", "b", "c"]
    print(",".join(reversed(parts)))
    print("".join(reversed("héllo")))
    print(b"-".join(reversed([b"x", b"yz"])))
    print("".join(reversed(digits(1234))))
    print(f"<{'|'.join(reversed(parts))}>")
    print(list(reversed(parts)), tuple(reversed(parts)), sorted(reversed([3, 1, 2])))
    print(sum(reversed([1, 2, 3])), max(reversed(range(4))), set(reversed([1, 1])))
    print([p.upper() for p in reversed(parts)], {p: len(p) for p in reversed(parts)})
    print([*reversed(parts), "end"], any(p == "a" for p in reversed(parts)))
    for i, part in enumerate(list(reversed(parts))):
        print(i, part)
    more = ["z"]
    more.extend(reversed(parts))
    print(more, parts)


if __name__ == "__main__":
    main()
