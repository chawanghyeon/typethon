class Meta(type):
    pass


class Shape(object, metaclass=Meta):
    pass


def main() -> None:
    print("shape")


if __name__ == "__main__":
    main()
