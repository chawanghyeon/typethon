class Detector:
    platform = None
    mode = None

    def show(self) -> str:
        return f"{self.platform}"


class Github(Detector):
    platform = "github"


class Local(Detector):
    platform = None


def main() -> None:
    print(Github().show(), Local().show())


if __name__ == "__main__":
    main()
