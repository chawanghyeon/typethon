import os
import tempfile


def main() -> None:
    first, second = os.path.abspath("tt_lib2_first"), os.path.abspath("tt_lib2_second")
    os.mkdir(first)
    os.mkdir(second)
    try:
        os.environ["TMPDIR"] = first
        print(os.path.basename(tempfile.gettempdir()))
        os.environ["TMPDIR"] = second
        print(os.path.basename(tempfile.gettempdir()))
        with tempfile.NamedTemporaryFile() as f:
            print(os.path.basename(os.path.dirname(f.name)))
        with tempfile.TemporaryDirectory() as made:
            print(os.path.basename(os.path.dirname(made)))
    finally:
        os.rmdir(first)
        os.rmdir(second)


if __name__ == "__main__":
    main()
