import os
import tempfile


def followed(first: str) -> list[str]:
    out: list[str] = []
    f = open(first)
    for line in f:
        word = line.strip()
        if word.startswith("go "):
            f = open(word[3:])
            break
        out.append(word)
    out.append(f.read())
    return out


def included(first: str) -> list[str]:
    out: list[str] = []
    f = open(first)
    for line in f:
        word = line.strip()
        if word.startswith("go "):
            inner = open(word[3:])
            out.append(inner.readline())
        else:
            out.append(word)
    return out


def tried(first: str) -> str:
    f = open(first)
    for line in f:
        word = line.strip()
        with open("seen", "a") as seen:
            seen.write(line)
            if word.startswith("go "):
                f = open(word[3:])
                break
    return f.readline()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)
        with open("outer", "w") as f:
            f.write("a\ngo inner\nb\n")
        with open("inner", "w") as f:
            f.write("x\ny\n")
        print(followed("outer"))
        print(included("outer"))
        print(repr(tried("outer")))
        os.chdir("/")


if __name__ == "__main__":
    main()
