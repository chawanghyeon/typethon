def main() -> None:
    with open("data.txt", "r+w") as f:
        print(f.read())
    with open("data.txt", "r+", newline="\r\n" if len("a") == 1 else None) as g:
        print(g.read())


if __name__ == "__main__":
    main()
