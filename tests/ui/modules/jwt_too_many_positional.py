import jwt


def main() -> None:
    print(jwt.decode("a.b.c", "key", ["HS256"], None, "web"))


if __name__ == "__main__":
    main()
