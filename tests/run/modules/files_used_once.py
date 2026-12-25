import os


def main() -> None:
    open("made.txt", "w").write("a\nb\n")
    print(open("made.txt").read())
    print(open("made.txt").readlines())
    open("made.txt", "w").close()
    print(os.path.getsize("made.txt"))
    os.remove("made.txt")


if __name__ == "__main__":
    main()
