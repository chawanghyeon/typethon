import tarfile


def main() -> None:
    check = tarfile.data_filter
    with tarfile.open("a.tar") as tar:
        for member in tar:
            print(check(member, "out"))


if __name__ == "__main__":
    main()
