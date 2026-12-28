def written(n: int) -> None:
    print(f"[{n:05c}] [{n:*=5c}] [{n:=5c}] [{n:*>5c}] [{n:*<5c}] [{n:*^5c}]")


def given(n: int, spec: str) -> None:
    print(f"[{n:{spec}}] [{format(n, spec)}]")


def main() -> None:
    for n in [43, 45, 32, 65, 233]:
        written(n)
        given(n, "05c")
        given(n, "*=5c")
    print(f"[{-7:05}] [{7:+05}] [{255:#07x}]")


if __name__ == "__main__":
    main()
