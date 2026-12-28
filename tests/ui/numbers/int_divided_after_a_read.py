def shown(count: int, half: bool) -> str:
    size = count
    text = f"{size}"
    if half:
        size /= 2
        return f"{text} {size}"
    return text


def main() -> None:
    n = 10
    print("start", n)
    print("doubled", n * 2)
    n /= 4
    n += 1
    print(f"end {n}")
    print(shown(3, True), shown(3, False))


if __name__ == "__main__":
    main()
