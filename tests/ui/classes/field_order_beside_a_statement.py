class Page:
    def __init__(self, width: int) -> None:
        print("page", width); self.show()
        self.width: int = width

    def show(self) -> None:
        print("shown")
        print(self)


def main() -> None:
    print(Page(3).width)


if __name__ == "__main__":
    main()
