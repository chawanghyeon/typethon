TITLE = "a"
def f(name: str) -> str:
    global TITLE
    TITLE = TITLE + name
    return TITLE
def main() -> None:
    print(f("x"))
if __name__ == "__main__":
    main()
