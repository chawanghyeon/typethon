import socket


def main() -> None:
    try:
        print(socket.gethostbyname("<broadcast>"))
    except socket.gaierror:
        print("no such host")
    print(socket.gethostbyname("255.255.255.255"), socket.gethostbyname("") == "0.0.0.0")


if __name__ == "__main__":
    main()
