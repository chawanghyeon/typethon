from jose import jwt


def main() -> None:
    print(jwt.decode("a.b.c", "key", algorithms=["HS256"], options={"require_exp": True, "require": ["exp"]}))


if __name__ == "__main__":
    main()
