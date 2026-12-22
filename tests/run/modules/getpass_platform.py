import getpass
import platform


def main() -> None:
    print(len(getpass.getuser()) > 0)
    print(platform.system(), platform.machine() != "", platform.node() != "")
    print(platform.python_version(), platform.python_implementation())
    print(platform.release() != "", platform.version() != "")


if __name__ == "__main__":
    main()
