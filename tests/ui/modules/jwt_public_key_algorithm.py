import jwt

KEY = "secret"
ALGORITHM = "RS256"


def main() -> None:
    print(jwt.encode({"sub": "ann"}, KEY, algorithm=ALGORITHM))
    print(jwt.decode("a.b.c", KEY, algorithms=["HS256", "ES256"]))


if __name__ == "__main__":
    main()
