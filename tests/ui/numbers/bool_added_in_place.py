def depth_of(text: str) -> int:
    depth = 0
    for char in text:
        depth += char == "<"
    return depth


def main() -> None:
    print(depth_of("<<a>"))


if __name__ == "__main__":
    main()
