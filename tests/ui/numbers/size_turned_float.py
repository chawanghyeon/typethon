def human(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f TB" % size


def main() -> None:
    print(human(5000), human(3))


if __name__ == "__main__":
    main()
