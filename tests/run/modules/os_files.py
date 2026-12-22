import os

BASE = "/tmp/typethon_os_files"


def main() -> None:
    leaf = os.path.join(BASE, "a", "b")
    os.makedirs(leaf, exist_ok=True)
    os.makedirs(leaf, exist_ok=True)
    print(os.listdir(BASE), os.path.isdir(leaf))
    try:
        os.makedirs(leaf)
    except FileExistsError:
        print("exists")
    try:
        os.remove(os.path.join(BASE, "nothing"))
    except FileNotFoundError as e:
        print(str(e).startswith("[Errno 2] No such file or directory: "))
    try:
        os.remove(BASE)
    except OSError:
        print("not a file")
    try:
        os.listdir("/etc/passwd")
    except NotADirectoryError as e:
        print(e)
    try:
        os.listdir("/no/such/directory")
    except OSError as e:
        print(e)
    print(len(os.listdir(".")) >= 0)


if __name__ == "__main__":
    main()
