class Box:
    def __init__(self, size: int) -> None:
        self.size = size


def label(box: Box) -> str:
    return f'é {box.size}: {getattr(box, "title", "no title")}!'


def main() -> None:
    print(label(Box(3)))
    print(label(Box(4)))


if __name__ == "__main__":
    main()
