user = None
secret = None
port = None


def get_cfg() -> tuple[str, str | None, int]:
    return "me", "s", 8080


def connect() -> str:
    global user
    global secret, port
    if not user or not secret:
        user, secret, port = get_cfg()
    return f"{user} {secret} {port}"


def main() -> None:
    print(connect())
    print(connect(), user)


if __name__ == "__main__":
    main()
