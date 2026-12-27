import counter


def main() -> None:
    from report import shown

    counter.bump()
    print(shown())


if __name__ == "__main__":
    main()
