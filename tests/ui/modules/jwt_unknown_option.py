import jwt

OPTIONS = {"verify_expiry": False}


def main() -> None:
    print(jwt.decode("a.b.c", "key", algorithms=["HS256"], options={"verify_exp": False, "strict_audience": True}))
    print(jwt.decode("a.b.c", "key", ["HS256"], {"require_exp": True}))
    print(jwt.decode("a.b.c", "key", algorithms=["HS256"], options=OPTIONS))


if __name__ == "__main__":
    main()
