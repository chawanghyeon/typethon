def shown(n: int) -> str:
    try:
        if n == 0:
            raise KeyError(7)
        if n == 1:
            raise KeyError("name")
        raise ValueError("text")
    except Exception as e:
        return f"{type(e).__name__} {e.args} {e}"


def main() -> None:
    for n in range(3):
        try:
            print(shown(n))
        except NotImplementedError as refused:
            print("refused:", refused)


if __name__ == "__main__":
    main()
