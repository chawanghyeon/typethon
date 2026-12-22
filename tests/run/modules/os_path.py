import os


def stem(path: str) -> str:
    root, ext = os.path.splitext(path)
    return root + "|" + ext


def main() -> None:
    print(os.path.join("a", "b"))
    print(os.path.join("a/", "b"))
    print(os.path.join("a", "/b"))
    print(os.path.join("", "b"))
    print(os.path.join("a", "b", "c.txt"))
    print(os.path.basename("a/b/c.txt"), os.path.basename("a/b/"), os.path.basename("c"))
    print(os.path.dirname("a/b/c.txt"), os.path.dirname("/c.txt"), os.path.dirname("c.txt"), os.path.dirname("a//b"))
    print(os.path.splitext("a/b/c.tar.gz"))
    print(stem(".bashrc"), stem("a.b/c"), stem("x.."), stem("report.txt"))
    print(os.path.exists("/"), os.path.isdir("/"), os.path.isfile("/"))
    print(os.path.exists("/no/such/path"), os.path.isfile("/no/such/path"))
    print(os.sep, os.name)


if __name__ == "__main__":
    main()
