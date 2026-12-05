def main() -> None:
    seen = {}
    if "a" in seen:
        print("yes")
    seen["a"] = True


if __name__ == "__main__":
    main()
