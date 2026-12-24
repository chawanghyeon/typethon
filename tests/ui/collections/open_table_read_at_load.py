seen = {}
out = []
print("a" in seen, len(out))
seen["a"] = True
out.append(1)


def main() -> None:
    held = {}
    empty = []
    print("a" in held, len(empty))


if __name__ == "__main__":
    main()
