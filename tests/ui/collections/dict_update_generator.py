def main() -> None:
    d = {"a": 1}
    d.update((k, 1) for k in ["b"])
    print(d)


if __name__ == "__main__":
    main()
