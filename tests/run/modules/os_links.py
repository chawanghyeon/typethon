import os
import shutil

BASE = f"/tmp/typethon_os_links_{os.getpid()}"


def put(name: str, text: str) -> str:
    path = os.path.join(BASE, name)
    with open(path, "w") as f:
        f.write(text)
    return path


def renamed() -> None:
    first, second = put("one", "1"), put("two", "22")
    os.rename(first, os.path.join(BASE, "three"))
    os.replace(second, os.path.join(BASE, "three"))
    print(sorted(os.listdir(BASE)), os.path.exists(first))
    try:
        os.rename("/no/such/a", "/no/such/b")
    except FileNotFoundError as e:
        print(e)
    try:
        os.replace(src="/no/such/a", dst="/no/such/b")
    except OSError as e:
        print(e.errno, e.filename)


def linked() -> None:
    link = os.path.join(BASE, "link")
    os.symlink("three", link)
    print(os.path.islink(link), os.path.islink(BASE), os.path.islink("/no/such"), os.readlink(link))
    with open(link) as f:
        print(f.read())
    try:
        os.symlink("other", link)
    except FileExistsError as e:
        print(str(e).replace(BASE, "BASE"))
    try:
        print(os.readlink(BASE))
    except OSError as e:
        print(str(e).replace(BASE, "BASE"))


def main() -> None:
    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(BASE)
    renamed()
    linked()
    shutil.rmtree(BASE)


if __name__ == "__main__":
    main()
