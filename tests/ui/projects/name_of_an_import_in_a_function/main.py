from compat import doubled, json, show


def main() -> None:
    from compat import twice

    print(show(1), json.dumps(2), doubled(3), twice(4))


if __name__ == "__main__":
    main()
