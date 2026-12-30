def known(word: str | None) -> bool:
    return word in ["a", None, "b"]


def main() -> None:
    print("a" in [None, "a"], "z" not in (None, "a"), "b" in {"b", None})
    print(known("b"), known(None), known("c"))


if __name__ == "__main__":
    main()
