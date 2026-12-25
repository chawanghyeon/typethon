import getpass
import os
import socket


def secret() -> str:
    return getpass.getpass("Password: ", echo_char="*")


def width(size: tuple[int, int]) -> int:
    return os.terminal_size(size).columns


def reached(name: str) -> bool:
    try:
        socket.gethostbyname(name)
    except socket.error:
        return False
    return True


def main() -> None:
    print(secret(), width((80, 24)), reached("localhost"))


if __name__ == "__main__":
    main()
