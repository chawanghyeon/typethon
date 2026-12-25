import getpass
import platform


def main() -> None:
    print(len(getpass.getuser()) > 0)
    print(platform.system(), platform.machine() != "", platform.node() != "")
    print(platform.python_version(), platform.python_implementation())
    print(platform.release() != "", platform.version() != "")
    print(platform.platform())
    print(platform.platform(terse=True), platform.platform(aliased=True) == platform.platform())


if __name__ == "__main__":
    main()
