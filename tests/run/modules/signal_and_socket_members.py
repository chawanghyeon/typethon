import signal
import socket


def main() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        print([s.family], [s.type])
        print(s.family == socket.AF_INET, socket.AF_INET, f"{socket.AF_INET}")
    print([socket.AF_INET], [socket.SOCK_STREAM])
    print([signal.SIGINT, signal.SIGTERM], signal.SIGINT)
    print(f"{signal.SIGINT!r}")


if __name__ == "__main__":
    main()
