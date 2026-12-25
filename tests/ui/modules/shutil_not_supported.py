import shutil


def report(path: str) -> None:
    print(path)


def main() -> None:
    shutil.make_archive("out", "gztar", "tree")
    shutil.unpack_archive("out.tar.gz", "back", format="gztar")
    shutil.rmtree("back", onerror=report)


if __name__ == "__main__":
    main()
