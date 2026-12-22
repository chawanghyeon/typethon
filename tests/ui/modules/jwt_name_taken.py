import jwt


class DecodeError(Exception):
    pass


def main() -> None:
    print(jwt.encode({"sub": "ann"}, "key", algorithm="HS256"))


if __name__ == "__main__":
    main()
