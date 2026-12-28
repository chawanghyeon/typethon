import os
import tempfile


def main() -> None:
    folder = os.path.abspath("tt_lib2_prefix")
    os.mkdir(folder)
    try:
        with tempfile.NamedTemporaryFile(prefix=os.path.join(folder, "part-")) as f:
            print(os.path.dirname(f.name) == folder, os.path.basename(f.name)[:5], len(os.listdir(folder)))
        made = tempfile.mkdtemp(prefix=os.path.join(folder, "sub-"), dir="tt_lib2_no_such_folder")
        print(os.path.dirname(made) == folder, os.path.basename(made)[:4])
        os.rmdir(made)
    except FileNotFoundError:
        print("FileNotFoundError")
    finally:
        os.rmdir(folder)


if __name__ == "__main__":
    main()
