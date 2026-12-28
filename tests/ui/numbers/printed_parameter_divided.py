def steps(size: int) -> None:
    print("size", size)
    for unit in ["B", "KB", "MB"]:
        print(unit, size)
        if size < 1024:
            break
        size /= 1024


def main() -> None:
    steps(12)
    steps(4096)


if __name__ == "__main__":
    main()
