import os
import tempfile


def main() -> None:
    with tempfile.TemporaryDirectory() as outer:
        os.chdir(outer)
        os.mkdir("base")
        made = tempfile.mkdtemp(prefix="p-", dir="base")
        print(os.path.isabs(made), os.path.basename(made)[:2], os.path.isdir(made))
        print(os.path.isabs(tempfile.mkdtemp(dir="")), os.path.dirname(tempfile.mkdtemp(dir="base/")).endswith("base"))
        with tempfile.TemporaryDirectory(dir="base") as name:
            print(os.path.isabs(name), os.path.exists(name))
        with tempfile.NamedTemporaryFile(dir="base") as f:
            print(os.path.isabs(f.name), os.path.exists(f.name))
        number, path = tempfile.mkstemp(dir="base")
        os.close(number)
        print(os.path.isabs(path), len(os.listdir("base")))
        os.chdir("/")


if __name__ == "__main__":
    main()
