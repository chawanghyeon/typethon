class Spec:
    KNOWN = ("2.0", "3.0")

    def __init__(self, path: str) -> None:
        self.path: str = path
        self.version, self.family = self.detect()

    def detect(self) -> tuple[str, str]:
        found = self.path.rpartition("-")[2]
        if found not in self.KNOWN:
            raise ValueError(f"{self.path!r} is not one of {', '.join(self.KNOWN)}")
        return found, f"v{found[0]}"


def main() -> None:
    spec = Spec("api-3.0")
    print(spec.version, spec.family, spec.path)
    try:
        Spec("api-1.0")
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
