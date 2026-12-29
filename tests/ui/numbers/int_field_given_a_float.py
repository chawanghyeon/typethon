class Bucket:
    def __init__(self, rate: int) -> None:
        self.rate: int = rate
        self.allowance: int = rate
        self.spent: int = 0

    def step(self, seconds: float) -> None:
        self.allowance = self.allowance + seconds * self.rate
        self.spent = self.spent + seconds
        if self.allowance < 1:
            self.allowance = 0


def main() -> None:
    bucket = Bucket(10)
    bucket.step(0.25)
    print(f"{bucket.allowance:.2f} {bucket.spent:.2f}")


if __name__ == "__main__":
    main()
