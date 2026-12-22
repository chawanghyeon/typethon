import jwt


def main() -> None:
    print(jwt.get_unverified_header("a.b.c"))


if __name__ == "__main__":
    main()
