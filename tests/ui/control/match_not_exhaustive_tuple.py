def main() -> None:
    x: int | None = None
    t = (True, x)
    match t:
        case (True, None):
            print("true without")
        case (False, _):
            print("false")


if __name__ == "__main__":
    main()
